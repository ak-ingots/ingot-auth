"""The sessions of a user in its own hands: listed, revoked, the others at once."""

import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import Caller

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.contrib.storages.memory import AuthMemoryActivitiesStorage
from ingot_auth.sessions import (
    AuthOwnSessionNotFoundError,
    AuthRevokeOwnSessionParameters,
    AuthSessionsUnit,
)
from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
)

from tests import ROOT, OperationsMixin, find_activities, get_sessions
from tests.sessions import MINUTE, NOW, ClockFixture

REVOKED: t.Final = AuthSessionCloseReason.REVOKED


class OwnSessionsTestCase(
    OperationsMixin, ClockFixture, unittest.IsolatedAsyncioTestCase
):
    """a1 signed in on a phone, then on a laptop, the one it calls from."""

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.project = AuthMemoryProject()
        self.sessions = self.project.auth.sessions
        # not in the order they open
        with mock.patch.object(
            AuthSessionsUnit, "_create_uid", side_effect=["s3", "s1", "s2"]
        ):
            self.phone = await self.sessions.open("a1", "nickname")
            self.now += MINUTE
            self.laptop = await self.sessions.open("a1", "nickname")
            self.another = await self.sessions.open("b2", "nickname")
        self.caller: Caller = await self.sessions.authenticate(self.laptop.token)
        await self.sessions.authenticate(self.phone.token)  # cached

    async def revoke(self, session_uid: str) -> None:
        parameters = AuthRevokeOwnSessionParameters(session_uid=session_uid)
        await self.run_operation(self.sessions.op_revoke_own, parameters, self.caller)

    async def get_reasons(self) -> dict[str, AuthSessionCloseReason | None]:
        sessions = await get_sessions(self.project, "a1")
        return {session.uid: session.close_reason for session in sessions}

    async def test_a_user_lists_its_open_sessions_the_current_marked(self) -> None:
        own = await self.run_operation(self.sessions.op_list_own, None, self.caller)
        self.assertEqual(
            [(s.uid, s.opened_at, s.is_current) for s in own],
            [("s3", NOW, False), ("s1", NOW + MINUTE, True)],
        )

    async def test_a_user_revokes_a_session_of_its_own(self) -> None:
        await self.revoke("s3")
        with self.assertRaises(AuthSessionNotFoundError):
            await self.sessions.authenticate(self.phone.token)
        self.assertEqual(await self.get_reasons(), {"s3": REVOKED, "s1": None})

    async def test_a_session_of_another_or_closed_is_not_found(self) -> None:
        await self.revoke("s3")
        for session_uid in ("s2", "s3", "unknown"):
            with self.subTest(session_uid=session_uid):
                with self.assertRaises(AuthOwnSessionNotFoundError) as error:
                    await self.revoke(session_uid)
                self.assertEqual(error.exception.session_uid, session_uid)
        await self.sessions.authenticate(self.another.token)  # kept

    async def test_a_user_revokes_its_other_sessions(self) -> None:
        await self.sessions.open("a1", "nickname")
        count = await self.run_operation(
            self.sessions.op_revoke_others, None, self.caller
        )
        self.assertEqual(count, 2)
        with self.assertRaises(AuthSessionNotFoundError):
            await self.sessions.authenticate(self.phone.token)
        for kept in (self.laptop, self.another):
            await self.sessions.authenticate(kept.token)

    async def test_a_revoke_not_recorded_closes_nothing(self) -> None:
        lost = AuthRevokeOwnSessionParameters(session_uid="s3")
        for factory, parameters in (
            (self.sessions.op_revoke_own, lost),
            (self.sessions.op_revoke_others, None),
        ):
            with self.subTest(factory.cls.__name__):
                with mock.patch.object(
                    AuthMemoryActivitiesStorage, "_append", side_effect=OSError
                ):
                    with self.assertRaises(OSError):
                        await self.run_operation(factory, parameters, self.caller)
                self.assertEqual(await self.get_reasons(), {"s3": None, "s1": None})

    async def test_a_session_closed_meanwhile_is_not_counted(self) -> None:
        storage = self.project.auth.storage.sessions
        get_open = type(storage)._get_open
        reads: list[str] = []

        async def closed_after(self: t.Any, uid: str) -> t.Any:
            read = await get_open(self, uid)
            if not reads:  # by another request, before the operation closes it
                (phone,) = [session for session in read if session.uid == "s3"]
                await storage.close(phone, AuthSessionCloseReason.SIGNED_OUT, NOW)
            reads.append(uid)
            return read

        with mock.patch.object(type(storage), "_get_open", closed_after):
            count = await self.run_operation(
                self.sessions.op_revoke_others, None, self.caller
            )
        self.assertEqual(count, 0)
        query = AuthActivityQuery(action=AuthActivityAction.REVOKE)
        self.assertEqual(await find_activities(self.project, query), ())

    async def test_a_caller_of_no_session_has_none_of_its_own(self) -> None:
        sessions = self.sessions
        self.assertEqual(await self.run_operation(sessions.op_list_own, None, ROOT), ())
        self.assertEqual(
            await self.run_operation(sessions.op_revoke_others, None, ROOT), 0
        )
        self.caller = ROOT
        with self.assertRaises(AuthOwnSessionNotFoundError):
            await self.revoke("s1")
