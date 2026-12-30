"""The sign-out: the session of the caller closed, its token working no more."""

import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import ANONYMOUS

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.contrib.storages.memory import AuthMemoryActivitiesStorage
from ingot_auth.storages import AuthSessionCloseReason, AuthSessionNotFoundError

from tests import ROOT, OperationsMixin, get_session


class SignOutTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.project = AuthMemoryProject()
        self.sessions = self.project.auth.sessions
        self.op_sign_out = self.project.auth.sign_out.op_sign_out
        self.opened = await self.sessions.open("a1", "nickname")
        self.caller = await self.sessions.authenticate(self.opened.token)  # cached

    async def get_close_reason(self) -> AuthSessionCloseReason | None:
        session = await get_session(self.project, self.opened.session_uid)
        return session.close_reason

    async def test_a_caller_signs_out_its_token_working_no_more(self) -> None:
        other = await self.sessions.open("a1", "nickname")
        await self.run_operation(self.op_sign_out, None, self.caller)
        with self.assertRaises(AuthSessionNotFoundError):
            await self.sessions.authenticate(self.opened.token)
        self.assertIs(await self.get_close_reason(), AuthSessionCloseReason.SIGNED_OUT)
        await self.sessions.authenticate(other.token)  # another of the profile
        # again, by a request that came with the caller: nothing to tell
        await self.run_operation(self.op_sign_out, None, self.caller)

    async def test_a_caller_of_no_session_signs_out_of_nothing(self) -> None:
        for caller in (ROOT, ANONYMOUS):
            with self.subTest(caller=caller):
                await self.run_operation(self.op_sign_out, None, caller)
        self.assertIsNone(await self.get_close_reason())

    async def test_a_sign_out_not_recorded_leaves_the_session_open(self) -> None:
        with mock.patch.object(
            AuthMemoryActivitiesStorage, "_append", side_effect=OSError
        ):
            with self.assertRaises(OSError):
                await self.run_operation(self.op_sign_out, None, self.caller)
        self.assertIsNone(await self.get_close_reason())

    async def test_a_session_closed_by_another_request_is_forgotten(self) -> None:
        storage_unit = self.project.auth.storage.sessions
        read = await storage_unit.get_open("a1")
        await storage_unit.close(
            read[0], AuthSessionCloseReason.REVOKED, read[0].opened_at
        )
        with mock.patch.object(type(storage_unit), "_get_open", return_value=read):
            await self.run_operation(self.op_sign_out, None, self.caller)
        with self.assertRaises(AuthSessionNotFoundError):
            await self.sessions.authenticate(self.opened.token)
        self.assertIs(await self.get_close_reason(), AuthSessionCloseReason.REVOKED)

    async def test_a_session_of_another_profile_is_not_found(self) -> None:
        reason = AuthSessionCloseReason.SIGNED_OUT
        with self.assertRaises(AuthSessionNotFoundError):
            await self.sessions.close("b2", self.opened.session_uid, reason)
        self.assertIsNone(await self.get_close_reason())
