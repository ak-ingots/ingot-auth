import contextlib
import datetime
import io
import os
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import Caller, OperationPermissionsError
from ingots.puer import Slot
from ingots.defaults.cli import CommandRunner

from ingot_auth.__main__ import (
    AuthMemoryProject,
    AuthMonthlyMemoryClosedSessionsStorage,
    AuthMonthlyMemorySessionsStorage,
    AuthMemoryUnit,
    AuthMonthlyMemoryStorage,
)
from ingot_auth.activities import AuthListActivitiesParameters
from ingot_auth.sessions import (
    AuthListClosedSessionsParameters,
    AuthListSessionsParameters,
)
from ingot_auth.storages import (
    AuthMembership,
    AuthSessionCloseReason,
    AuthSessionRecord,
    AuthSlice,
)
from tests import QUIET, ROOT, find_activities, get_sessions

NOW = datetime.datetime(2026, 11, 15, 12, tzinfo=datetime.UTC)
NOVEMBER = "202611010000"  # the slice of NOW


class RecordTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.project = AuthMemoryProject()
        self.sessions = self.project.auth.sessions
        await self.project.auth.storage.access.members.add(
            AuthMembership(group="auth.sessions.grp_admins", profile_uid="op")
        )

    async def run_operation(
        self, factory: t.Any, parameters: t.Any, caller: Caller
    ) -> t.Any:
        operations = self.project.operations
        metadata = operations.create_metadata(caller)
        return await operations.runner.run(factory, parameters, metadata)

    async def caller_of(self, uid: str) -> Caller:
        opened = await self.sessions.open(uid, "nickname", {})
        return await self.sessions.authenticate(opened.token)

    async def test_the_record_tells_when_and_why_the_log_who(self) -> None:
        phone = await self.sessions.open("a1", "nickname", {1: "phone"})
        tablet = await self.sessions.open("a1", "nickname", {1: "tablet"})
        user = await self.caller_of("a1")
        await self.run_operation(self.sessions.op_revoke_others, None, user)
        await self.run_operation(self.project.auth.sign_out.op_sign_out, None, user)
        kept = await self.sessions.open("a1", "nickname", {})
        operator = await self.caller_of("op")
        record = await self.run_operation(
            self.sessions.op_list_closed,
            AuthListClosedSessionsParameters(profile_uid="a1"),
            operator,
        )
        # the latest closed first: the sign-out, then the two revoked at once
        self.assertEqual(record[0].close_reason, AuthSessionCloseReason.SIGNED_OUT)
        self.assertEqual(
            {(s.uid, s.close_reason) for s in record[1:]},
            {
                (phone.session_uid, AuthSessionCloseReason.REVOKED),
                (tablet.session_uid, AuthSessionCloseReason.REVOKED),
            },
        )
        (by_phone,) = [s for s in record if s.uid == phone.session_uid]
        self.assertEqual(by_phone.attr_values, {1: "phone"})
        self.assertNotIn(phone.token, repr(record))
        for session in record:
            query = AuthListActivitiesParameters(
                entity_type="auth.sessions", entity_uid=session.uid
            )
            (closed,) = await find_activities(self.project, query)
            self.assertEqual(closed.who, "a1")
        open_only = await self.run_operation(
            self.sessions.op_list,
            AuthListSessionsParameters(profile_uid="a1"),
            operator,
        )
        self.assertEqual([s.uid for s in open_only], [kept.session_uid])

    async def test_an_empty_archive_has_no_closed_session(self) -> None:
        closed = await self.run_operation(
            self.sessions.op_list_closed, AuthListClosedSessionsParameters(), ROOT
        )
        self.assertEqual(closed, ())

    async def test_an_expired_session_is_closed_by_the_server(self) -> None:
        opened = await self.sessions.open("a1", "nickname", {})
        later = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=31)
        with mock.patch.object(type(self.sessions), "_get_now", return_value=later):
            with contextlib.suppress(Exception):
                await self.sessions.authenticate(opened.token)
        # closed in a month to come, in the slice of then
        (record,) = await get_sessions(self.project, "a1")
        self.assertEqual(record.close_reason, AuthSessionCloseReason.EXPIRED_ABSOLUTE)
        query = AuthListActivitiesParameters(entity_uid=opened.session_uid)
        (expired,) = await find_activities(self.project, query)
        self.assertEqual(expired.who, "auth.system")

    async def test_the_user_may_not_read_the_record(self) -> None:
        user = await self.caller_of("a1")
        with self.assertRaises(OperationPermissionsError):
            await self.run_operation(
                self.sessions.op_list,
                AuthListSessionsParameters(profile_uid="a1"),
                user,
            )


class SeededClosedSessionsStorage(AuthMonthlyMemoryClosedSessionsStorage):
    """Two sessions of a1 closed in November, the slice of NOW."""

    def __init__(self) -> None:
        super().__init__()
        later = NOW + datetime.timedelta(hours=1)
        self._slices[NOVEMBER] = AuthSlice(
            uid=NOVEMBER,
            since=datetime.datetime(2026, 11, 1, tzinfo=datetime.UTC),
            until=datetime.datetime(2026, 12, 1, tzinfo=datetime.UTC),
            count=0,
            location=NOVEMBER,
        )
        self._records[NOVEMBER] = [
            AuthSessionRecord(
                uid="s1",
                profile_uid="a1",
                method="nickname",
                token_hash="h1",
                attr_values={2: "PL", 1: "iPhone"},
                opened_at=NOW,
                seen_at=NOW,
                closed_at=later,
                close_reason=AuthSessionCloseReason.REVOKED,
            ),
            AuthSessionRecord(
                uid="s2",
                profile_uid="a1",
                method="email_code",
                token_hash="h2",
                attr_values={},
                opened_at=later,
                seen_at=later,
                closed_at=later + datetime.timedelta(minutes=1),
                close_reason=AuthSessionCloseReason.EXPIRED_IDLE,
            ),
        ]


class SeededSessionsStorage(AuthMonthlyMemorySessionsStorage):
    closed = Slot(SeededClosedSessionsStorage)

    def __init__(self) -> None:
        super().__init__()
        later = NOW + datetime.timedelta(hours=1)
        self._sessions["s3"] = AuthSessionRecord(
            uid="s3",
            profile_uid="a1",
            method="nickname",
            token_hash="h3",
            attr_values={},
            opened_at=later,
            seen_at=later,
        )


class SeededStorage(AuthMonthlyMemoryStorage):
    sessions = Slot(SeededSessionsStorage)


class SeededAuthUnit(AuthMemoryUnit):
    storage = Slot(SeededStorage)


class SeededProject(AuthMemoryProject):
    auth = Slot(SeededAuthUnit)


class CommandsTestCase(unittest.TestCase):
    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))

    def run_project(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = CommandRunner(SeededProject, [*QUIET, *argv]).run()
        return code, out.getvalue()

    def test_the_record_of_a_profile_is_printed(self) -> None:
        self.assertEqual(
            self.run_project(
                "auth", "sessions", "list-closed", "a1", "--slice", NOVEMBER
            ),
            (
                0,
                "s2\temail_code\t2026-11-15T13:00:00+00:00\t2026-11-15T13:00:00+00:00"
                "\t2026-11-15T13:01:00+00:00\texpired_idle\n"
                "s1\tnickname\t2026-11-15T12:00:00+00:00\t2026-11-15T12:00:00+00:00"
                "\t2026-11-15T13:00:00+00:00\trevoked\t1=iPhone\t2=PL\n",
            ),
        )
        self.assertEqual(
            self.run_project("auth", "sessions", "slices", "list"),
            (
                0,
                f"{NOVEMBER}\t2026-11-01T00:00:00+00:00\t2026-12-01T00:00:00+00:00"
                f"\t2\t{NOVEMBER}\n",
            ),
        )
        self.assertEqual(
            self.run_project("auth", "sessions", "slices", "delete", NOVEMBER),
            (
                0,
                f"{NOVEMBER}\t2026-11-01T00:00:00+00:00\t2026-12-01T00:00:00+00:00"
                f"\t2\t{NOVEMBER}\n",
            ),
        )
        self.assertEqual(
            self.run_project("auth", "sessions", "list", "a1"),
            (0, "s3\tnickname\t2026-11-15T13:00:00+00:00\t2026-11-15T13:00:00+00:00\n"),
        )
