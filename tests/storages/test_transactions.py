"""The events held by a transaction of the storage: the facade of the core."""

import asyncio
import dataclasses
import datetime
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
from ingot_auth.storages import (
    AuthProfile,
    AuthProfileNotFoundError,
    AuthWriteConflictError,
)

NOW: t.Final = datetime.datetime(2026, 12, 26, tzinfo=datetime.UTC)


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


class Conflict(Exception):
    pass


class ConflictingStorage(AuthMonthlyMemoryStorage):
    """Its first commits, ``conflicts`` of them, fail as those of a server do."""

    CONFLICT_DELAYS = (0.001,) * 3

    conflicts = 0

    @t.override
    async def _commit(self, transaction: object) -> None:
        if self.conflicts:
            self.conflicts -= 1
            await self._rollback(transaction)
            raise Conflict
        await super()._commit(transaction)

    @t.override
    def _is_conflict(self, error: BaseException) -> bool:
        return isinstance(error, Conflict)


class ConflictingAuth(AuthMemoryUnit):
    storage = Slot(ConflictingStorage)


class ConflictingProject(ShopProject):
    auth = Slot(ConflictingAuth)


class TransactionsTestCase(unittest.IsolatedAsyncioTestCase):
    """A transaction run again on a conflict with another."""

    @t.override
    async def asyncSetUp(self) -> None:
        self.project = ConflictingProject()
        self.storage = self.project.auth.storage
        self.metadata = self.project.operations.create_metadata(caller=Caller(uid="u"))
        self.runs = 0

    async def write(self, conflicts: int, error: Exception | None = None) -> None:
        self.storage.conflicts = conflicts
        async for transaction in self.storage.transactions(owner="a1"):
            async with transaction:
                self.runs += 1
                shop = self.project.shop
                event = Written(uid=str(self.runs))
                self.project.events.publish(shop.ev_written, event, self.metadata)
                await self.storage.profiles.create(
                    AuthProfile(uid="a1", created_at=NOW)
                )
                if error is not None:
                    raise error

    async def test_it_is_run_again_till_it_is_kept(self) -> None:
        for conflicts in (0, 3):
            with self.subTest(conflicts=conflicts):
                await self.asyncSetUp()
                await self.write(conflicts)
                self.assertEqual(self.runs, conflicts + 1)
                await self.storage.profiles.get("a1")
                async with asyncio.timeout(10):
                    await self.project.events.join()
                # the event of the run kept alone
                self.assertEqual(self.project.shop.seen, [str(conflicts + 1)])

    async def test_the_last_conflict_is_raised_nothing_kept(self) -> None:
        with self.assertRaises(AuthWriteConflictError) as caught:
            await self.write(4)
        self.assertIsInstance(caught.exception.__cause__, Conflict)
        self.assertEqual(self.runs, 4)
        self.assertIn("try again", str(caught.exception))
        with self.assertRaises(AuthProfileNotFoundError):
            await self.storage.profiles.get("a1")

    async def test_a_storage_with_no_delays_runs_it_once(self) -> None:
        delays = AuthMonthlyMemoryStorage.CONFLICT_DELAYS
        with (
            mock.patch.object(ConflictingStorage, "CONFLICT_DELAYS", delays),
            self.assertRaises(AuthWriteConflictError),
        ):
            await self.write(1)
        self.assertEqual(self.runs, 1)

    async def test_it_waits_before_each_run_again(self) -> None:
        with (
            mock.patch.object(ConflictingStorage, "CONFLICT_DELAYS", (1, 10, 100)),
            mock.patch.object(asyncio, "sleep") as sleep,
        ):
            await self.write(3)
        for call, delay in zip(sleep.await_args_list, (1, 10, 100), strict=True):
            self.assertAlmostEqual(call.args[0], delay, delta=delay / 2)

    async def test_the_callers_are_forgotten_before_the_commit_and_after(self) -> None:
        sessions = self.project.auth.sessions
        seen: list[bool] = []

        async def forget(uid: str) -> None:
            seen.append(self.storage.get_transaction() is not None)

        with mock.patch.object(sessions, "forget_callers", forget):
            async for transaction in sessions.change_callers("a1"):
                async with transaction:
                    pass
            self.assertEqual(seen, [True, False])
            async for transaction in sessions.change_callers("a1"):
                async with transaction:
                    break
        self.assertEqual(seen, [True, False] * 2)

    async def test_another_error_is_raised_at_once(self) -> None:
        with self.assertRaises(LookupError):
            await self.write(0, LookupError())
        self.assertEqual(self.runs, 1)

    async def test_a_conflict_in_the_block_is_one_too(self) -> None:
        with self.assertRaises(AuthWriteConflictError):
            await self.write(0, Conflict())
        self.assertEqual(self.runs, 4)

    async def test_inside_another_it_is_run_once(self) -> None:
        with self.assertRaises(AuthWriteConflictError):
            async with self.storage.transaction(owner="a1"):
                await self.write(0, Conflict())
        self.assertEqual(self.runs, 1)
        self.runs = 0
        with self.assertRaises(AuthWriteConflictError):
            async with self.storage.transaction(owner="a1"):
                await self.write(0, AuthWriteConflictError.create())
        self.assertEqual(self.runs, 1)


class TransactionEventsTestCase(unittest.IsolatedAsyncioTestCase):
    project: ShopProject

    @t.override
    async def asyncSetUp(self) -> None:
        self.project = ShopProject()
        self.metadata = self.project.operations.create_metadata(caller=Caller(uid="u"))

    def publish(self, uid: str) -> None:
        shop = self.project.shop
        self.project.events.publish(shop.ev_written, Written(uid=uid), self.metadata)

    async def get_seen(self) -> list[str]:
        async with asyncio.timeout(10):
            await self.project.events.join()
        return self.project.shop.seen

    async def test_the_events_go_once_the_outermost_block_commits(self) -> None:
        storage = self.project.auth.storage
        async with storage.transaction(owner=None):
            async with storage.transaction(owner=None):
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
