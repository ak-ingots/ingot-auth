"""
The transactions of the storage: the profile they take, the events they hold,
the facade of the core.
"""

import asyncio
import contextvars
import dataclasses
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import (
    BaseOperation,
    Caller,
    OperationMetadata,
    Permissions,
)
from ingots.puer import Factories, Slot, Unit

from ingot_auth.__main__ import (
    AuthMemoryProject,
    AuthMemoryUnit,
    AuthMonthlyMemoryStorage,
)
from ingot_auth.contrib.storages.memory import AuthMemoryStorage
from ingot_auth.sessions import AuthSessionExpiredError, AuthSweepSessionsParameters
from ingot_auth.storages import (
    AuthSessionCloseReason,
    AuthWriteConflictError,
)

from tests import ROOT


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Written:
    uid: str


class SeeOperation(BaseOperation[Written, None]):
    project: "ShopProject"

    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(self, parameters: Written, metadata: OperationMetadata) -> None:
        self.project.shop.seen.append(parameters.uid)


class ShopUnit(Unit):
    ev_written = Factories[BaseOperation[Written, None]](SeeOperation)

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []


class FailingStorage(AuthMonthlyMemoryStorage):
    @t.override
    async def _commit(self, transaction: object) -> None:
        raise ConnectionError("the commit is lost")


class FailingAuth(AuthMemoryUnit):
    storage = Slot(FailingStorage)


class ShopProject(AuthMemoryProject):
    shop = Slot(ShopUnit)


class FailingProject(ShopProject):
    auth = Slot(FailingAuth)


class LockTestCase(unittest.IsolatedAsyncioTestCase):
    """The profile of a transaction, taken by it till it ends."""

    @t.override
    async def asyncSetUp(self) -> None:
        self.project = ShopProject()
        self.storage = self.project.auth.storage

    async def test_it_tries_again_after_each_delay_then_is_refused(self) -> None:
        with (
            mock.patch.object(AuthMemoryStorage, "LOCK_DELAYS", (1, 10)),
            mock.patch.object(asyncio, "sleep") as sleep,
        ):
            async with self.storage.transaction(owner="a1"):
                with self.assertRaises(AuthWriteConflictError) as caught:
                    await asyncio.create_task(self.take_apart())
        self.assertIn("try again", str(caught.exception))
        for call, delay in zip(sleep.await_args_list, (1, 10), strict=True):
            self.assertAlmostEqual(call.args[0], delay, delta=delay / 2)

    async def take_apart(self) -> None:
        # as another request: out of the transaction of the test
        async def take() -> None:
            async with self.storage.transaction(owner="a1"):
                pass

        await asyncio.create_task(take(), context=contextvars.Context())

    async def test_another_error_of_the_backend_is_raised_at_once(self) -> None:
        with (
            mock.patch.object(AuthMemoryStorage, "_begin", side_effect=LookupError),
            mock.patch.object(asyncio, "sleep") as sleep,
            self.assertRaises(LookupError),
        ):
            await self.take_apart()
        sleep.assert_not_called()

    async def test_a_conflict_in_the_block_is_told_as_one(self) -> None:
        # with a write out of any transaction
        with (
            mock.patch.object(AuthMemoryStorage, "_is_conflict", return_value=True),
            self.assertRaises(AuthWriteConflictError) as caught,
        ):
            async with self.storage.transaction(owner="a1"):
                raise LookupError
        self.assertIsInstance(caught.exception.__cause__, LookupError)

    async def test_a_conflict_at_the_commit_is_told_as_one(self) -> None:
        with (
            mock.patch.object(AuthMemoryStorage, "_is_conflict", return_value=True),
            mock.patch.object(AuthMemoryStorage, "_commit", side_effect=LookupError),
            self.assertRaises(AuthWriteConflictError),
        ):
            async with self.storage.transaction(owner="a1"):
                pass

    async def test_the_callers_are_forgotten_before_the_commit_and_after(self) -> None:
        sessions_unit = self.project.auth.sessions
        seen: list[bool] = []

        async def forget(uid: str) -> None:
            seen.append(self.storage.get_transaction() is not None)

        with mock.patch.object(sessions_unit, "forget_callers", forget):
            async with sessions_unit.change_callers("a1"):
                pass
        self.assertEqual(seen, [True, False])


class SessionLockTestCase(unittest.IsolatedAsyncioTestCase):
    """The requests of a session while another one has its profile."""

    @t.override
    async def asyncSetUp(self) -> None:
        self.project = ShopProject()
        self.storage = self.project.auth.storage
        self.sessions = self.project.auth.sessions
        # no request waits for it
        sleep = mock.patch.object(asyncio, "sleep", side_effect=AssertionError)
        self.enterContext(sleep)
        self.token = (await self.sessions.open("a1", "testing")).token

    async def authenticate(self, reason: AuthSessionCloseReason | None = None) -> None:
        lifetime = type(self.sessions.lifetime)

        async def call() -> None:
            await self.sessions.authenticate(self.token)

        with (
            mock.patch.object(lifetime, "check", return_value=reason),
            mock.patch.object(lifetime, "is_touch_due", return_value=True),
        ):
            async with self.storage.transaction(owner="a1"):
                await asyncio.create_task(call(), context=contextvars.Context())

    async def test_one_alive_goes_on_unseen(self) -> None:
        (before,) = await self.storage.sessions.get_open("a1")
        await self.authenticate()
        self.assertEqual(await self.storage.sessions.get_open("a1"), (before,))

    async def test_in_a_transaction_of_the_application_it_is_unseen(self) -> None:
        lifetime = type(self.sessions.lifetime)
        (before,) = await self.storage.sessions.get_open("a1")
        with mock.patch.object(lifetime, "is_touch_due", return_value=True):
            async with self.storage.transaction(owner="b2"):
                await self.sessions.authenticate(self.token)
        self.assertEqual(await self.storage.sessions.get_open("a1"), (before,))

    async def test_one_expired_is_told_so(self) -> None:
        with self.assertRaises(AuthSessionExpiredError):
            await self.authenticate(AuthSessionCloseReason.EXPIRED_IDLE)

    async def test_the_sweep_leaves_it_to_the_next(self) -> None:
        async def sweep() -> int:
            return await self.project.operations.runner.run(
                self.sessions.op_sweep,
                AuthSweepSessionsParameters(),
                self.project.operations.create_metadata(caller=ROOT),
            )

        lifetime = type(self.sessions.lifetime)
        idle = AuthSessionCloseReason.EXPIRED_IDLE
        with mock.patch.object(lifetime, "check", return_value=idle):
            async with self.storage.transaction(owner="a1"):
                task = asyncio.create_task(sweep(), context=contextvars.Context())
                self.assertEqual(await task, 0)
            self.assertEqual(await sweep(), 1)


class TransactionEventsTestCase(unittest.IsolatedAsyncioTestCase):
    project: ShopProject

    @t.override
    async def asyncSetUp(self) -> None:
        self.project = ShopProject()
        self.metadata = self.project.operations.create_metadata(caller=Caller(uid="u"))

    def publish(self, uid: str) -> None:
        shop_unit = self.project.shop
        self.project.events.publish(
            shop_unit.ev_written, Written(uid=uid), self.metadata
        )

    async def get_seen(self) -> list[str]:
        async with asyncio.timeout(10):
            await self.project.events.join()
        return self.project.shop.seen

    async def test_the_events_go_once_the_outermost_block_commits(self) -> None:
        storage_unit = self.project.auth.storage
        async with storage_unit.transaction(owner=None):
            async with storage_unit.transaction(owner=None):
                self.publish("a")
            self.assertEqual(await self.get_seen(), [])
        self.assertEqual(await self.get_seen(), ["a"])

    async def test_a_rollback_drops_them(self) -> None:
        for error_cls in (LookupError, asyncio.CancelledError):
            with self.subTest(error=error_cls.__name__):
                with self.assertRaises(error_cls):
                    async with self.project.auth.storage.transaction(owner=None):
                        self.publish("a")
                        raise error_cls
                self.assertEqual(await self.get_seen(), [])

    async def test_a_failed_commit_drops_them(self) -> None:
        self.project = FailingProject()
        with self.assertRaises(ConnectionError):
            async with self.project.auth.storage.transaction(owner=None):
                self.publish("a")
        self.assertEqual(await self.get_seen(), [])
