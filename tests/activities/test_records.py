import datetime
import typing as t
import unittest
from unittest import mock

from ingots.puer import Slot

from ingot_auth.__main__ import AuthMemoryProject, AuthMemoryUnit
from ingot_auth.activities import AuthListActivitiesParameters
from ingot_auth.methods import AuthMethodsUnit
from ingot_auth.sessions import AuthRevokeOwnSessionParameters
from ingot_auth.sign_in import AuthSignedIn, AuthStartSignInParameters
from ingot_auth.sign_up import AuthSignedUp, AuthStartSignUpParameters
from ingot_auth.storages import (
    AuthActivityAction,
    AuthMembership,
)
from ingot_auth.testing.methods import AuthTestingMethod, AuthTestingStart

from tests import OperationsMixin, find_activities


class TstMethodsUnit(AuthMethodsUnit):
    testing = Slot(AuthTestingMethod)


class TstAuthUnit(AuthMemoryUnit):
    methods = Slot(TstMethodsUnit)


class TstProject(AuthMemoryProject):
    auth = Slot(TstAuthUnit)


class ActivityRecordsTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    """Each change of state of the core recorded, by its action and context."""

    RUN_UID = "r1"

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.project = TstProject()
        self.auth = self.project.auth

    async def last(self, count: int = 1) -> t.Any:
        query = AuthListActivitiesParameters(limit=count)
        return await find_activities(self.project, query)

    async def sign_up_and_in(self) -> tuple[str, AuthSignedIn]:
        caller = self.project.auth.get_caller()
        start = AuthTestingStart(subject="a@b.c")
        signed_up = await self.run_operation(
            self.auth.sign_up.op_start,
            AuthStartSignUpParameters(method="testing", parameters=start),
            caller,
        )
        assert isinstance(signed_up, AuthSignedUp)
        signed_in = await self.run_operation(
            self.auth.sign_in.op_start,
            AuthStartSignInParameters(method="testing", parameters=start),
            caller,
        )
        assert isinstance(signed_in, AuthSignedIn)
        return signed_up.uid, signed_in

    async def test_the_sign_up_and_the_sign_in_are_recorded(self) -> None:
        uid, signed_in = await self.sign_up_and_in()
        sign_in, bound, created = await self.last(3)
        self.assertEqual(
            [(r.who, r.action, r.entity_type, r.entity_uid) for r in (created, bound)],
            [
                ("auth.system", AuthActivityAction.CREATE, "auth.profiles", uid),
                ("auth.system", AuthActivityAction.BIND, "auth.profiles", uid),
            ],
        )
        self.assertEqual(
            (created.context, bound.context),
            ({"method": "testing", "identifier_kind": "testing"}, {"kind": "testing"}),
        )
        self.assertEqual(
            (sign_in.action, sign_in.entity_type, sign_in.entity_uid, sign_in.context),
            (
                AuthActivityAction.SIGN_IN,
                "auth.sessions",
                signed_in.session_uid,
                {"uid": uid, "method": "testing"},
            ),
        )

    async def test_the_end_of_the_sessions_is_recorded(self) -> None:
        uid, signed_in = await self.sign_up_and_in()
        sessions = self.auth.sessions
        caller = await sessions.authenticate(signed_in.token)
        other = await sessions.open(uid, "testing")
        another = await sessions.open(uid, "testing")
        await self.run_operation(
            sessions.op_revoke_own,
            AuthRevokeOwnSessionParameters(session_uid=other.session_uid),
            caller,
        )
        await self.run_operation(sessions.op_revoke_others, None, caller)
        await self.run_operation(self.auth.sign_out.op_sign_out, None, caller)
        sign_out, revoke_others, revoke_own = await self.last(3)
        self.assertEqual(
            [(r.action, r.entity_uid) for r in (revoke_own, revoke_others, sign_out)],
            [
                (AuthActivityAction.REVOKE, other.session_uid),
                (AuthActivityAction.REVOKE, another.session_uid),
                (AuthActivityAction.SIGN_OUT, signed_in.session_uid),
            ],
        )
        self.assertEqual(
            {(r.who, r.session_uid) for r in (sign_out, revoke_own)},
            {(uid, signed_in.session_uid)},
        )

    async def test_a_session_expiring_is_recorded_by_the_server(self) -> None:
        uid, signed_in = await self.sign_up_and_in()
        sessions = self.auth.sessions
        later = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=31)
        with (
            mock.patch.object(type(sessions), "_get_now", return_value=later),
            self.assertLogs("ingot_auth.sessions", "INFO") as logs,
        ):
            with self.assertRaises(Exception):
                await sessions.authenticate(signed_in.token)
        (expired,) = await self.last()
        self.assertEqual(
            (expired.who, expired.session_uid, expired.action, expired.context),
            (
                "auth.system",
                None,
                AuthActivityAction.EXPIRE,
                {"reason": "expired_absolute"},
            ),
        )
        self.assertIn(expired.run_uid, logs.output[0])

    async def test_the_members_are_recorded(self) -> None:
        uid, _ = await self.sign_up_and_in()
        members = self.auth.access.members
        membership = AuthMembership(group="auth.sessions.grp_admins", profile_uid=uid)
        await self.run_operation(members.op_add, membership)
        await self.run_operation(members.op_remove, membership)
        unbound, bound = await self.last(2)
        self.assertEqual(
            [
                (r.action, r.entity_type, r.entity_uid, r.context)
                for r in (bound, unbound)
            ],
            [
                (
                    AuthActivityAction.BIND,
                    "auth.access.members",
                    uid,
                    {"group": "auth.sessions.grp_admins"},
                ),
                (
                    AuthActivityAction.UNBIND,
                    "auth.access.members",
                    uid,
                    {"group": "auth.sessions.grp_admins"},
                ),
            ],
        )
