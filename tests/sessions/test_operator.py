"""The sessions in the hands of an operator: read, revoked, swept, on the CLI too."""

import datetime
import os
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import Caller, OperationPermissionsError
from ingots.puer import Slot

from ingot_auth.__main__ import (
    AuthMemoryProject,
    AuthMemoryUnit,
    AuthMonthlyMemoryClosedSessionsStorage,
    AuthMonthlyMemorySessionsStorage,
    AuthMonthlyMemoryStorage,
)
from ingot_auth.activities import AuthActivitiesUnit
from ingot_auth.contrib.storages.memory import AuthMemoryActivitiesStorage
from ingot_auth.sessions import (
    AuthListClosedSessionsParameters,
    AuthListSessionsParameters,
    AuthRevokeAllSessionsParameters,
    AuthSessionsUnit,
    AuthSweepSessionsParameters,
)
from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthMembership,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
    AuthSessionRecord,
    AuthSlice,
)

from tests import ROOT, CommandsMixin, OperationsMixin, find_activities, masks
from tests.sessions import DAY, NOW, ClockFixture

HOUR: t.Final = datetime.timedelta(hours=1)
OF_A1: t.Final = AuthRevokeAllSessionsParameters(profile_uid="a1")


class OperatorTestCase(OperationsMixin, ClockFixture, unittest.IsolatedAsyncioTestCase):
    """An operator, op, of the admins of the sessions."""

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.project = AuthMemoryProject()
        self.sessions = self.project.auth.sessions
        await self.project.auth.storage.access.members.add(
            AuthMembership(group="auth.sessions.grp_admins", profile_uid="op")
        )
        self.operator = await self.sign_in("op")

    async def sign_in(self, uid: str) -> Caller:
        opened = await self.sessions.open(uid, "nickname")
        return await self.sessions.authenticate(opened.token)

    async def get_recorded(self, action: AuthActivityAction) -> list[tuple[str, str]]:
        """Who did it and of what session, in the log."""
        query = AuthActivityQuery(action=action)
        records = await find_activities(self.project, query)
        return [(record.who, record.entity_uid) for record in records]

    async def test_every_open_session_of_a_profile_is_revoked(self) -> None:
        opened = [await self.sessions.open(uid, "nickname") for uid in ("a1", "a1")]
        other = await self.sessions.open("b1", "nickname")
        for session in opened:
            await self.sessions.authenticate(session.token)  # cached
        revoke = self.sessions.op_revoke_all
        self.assertEqual(await self.run_operation(revoke, OF_A1, self.operator), 2)
        for session in opened:
            with self.assertRaises(AuthSessionNotFoundError):
                await self.sessions.authenticate(session.token)
        await self.sessions.authenticate(other.token)
        self.assertCountEqual(
            await self.get_recorded(AuthActivityAction.REVOKE),
            [("op", session.session_uid) for session in opened],
        )
        for uid in ("a1", "nobody"):  # none left, none of an unknown profile
            parameters = AuthRevokeAllSessionsParameters(profile_uid=uid)
            self.assertEqual(
                await self.run_operation(revoke, parameters, self.operator), 0
            )

    async def test_a_session_closed_meanwhile_is_not_counted(self) -> None:
        await self.sign_in("a1")
        storage = self.project.auth.storage.sessions
        gone = await storage.get_open("a1")
        with mock.patch.object(type(storage), "_get_open", side_effect=[gone, ()]):
            count = await self.run_operation(
                self.sessions.op_revoke_all, OF_A1, self.operator
            )
        self.assertEqual(count, 0)
        self.assertEqual(await self.get_recorded(AuthActivityAction.REVOKE), [])

    async def test_a_session_closed_by_another_as_it_is_revoked_is_not_counted(
        self,
    ) -> None:
        await self.sign_in("a1")
        storage = self.project.auth.storage.sessions
        take = type(storage)._take

        async def take_late(self: t.Any, session_uid: str) -> t.Any:
            await take(self, session_uid)
            return await take(self, session_uid)

        with mock.patch.object(type(storage), "_take", take_late):
            count = await self.run_operation(
                self.sessions.op_revoke_all, OF_A1, self.operator
            )
        self.assertEqual(count, 0)
        self.assertEqual(await self.get_recorded(AuthActivityAction.REVOKE), [])

    async def test_the_expired_sessions_are_swept_a_page_at_a_time(self) -> None:
        self.project.settings.configs.apply({"AUTH_SESSION_CACHE_TTL": 90 * 86400})
        old = [await self.sessions.open(uid, "nickname") for uid in "aabbc"]
        for opened in old:
            await self.sessions.authenticate(opened.token)  # cached
        hashes = [session.token_hash for session in await self.get_all_open()]
        self.now += 30 * DAY
        fresh = await self.sessions.open("a", "nickname")
        self.assertEqual(await self.sweep(page_size=2), 6)  # the operator's too
        for token_hash in hashes:  # forgotten, before their requests come
            self.assertIsNone(await self.project.auth.cache.sessions.get(token_hash))
        for opened in old:
            with self.assertRaises(AuthSessionNotFoundError):
                await self.sessions.authenticate(opened.token)
        await self.sessions.authenticate(fresh.token)
        self.assertEqual(await self.sweep(), 0)
        closed = await self.run_operation(
            self.sessions.op_list_closed, AuthListClosedSessionsParameters()
        )
        self.assertEqual(
            {(session.close_reason, session.closed_at) for session in closed},
            {(AuthSessionCloseReason.EXPIRED_ABSOLUTE, self.now)},
        )
        self.assertCountEqual(
            await self.get_recorded(AuthActivityAction.EXPIRE),
            [("op", session.uid) for session in closed],
        )

    async def sweep(self, page_size: int = 1000) -> t.Any:
        parameters = AuthSweepSessionsParameters(page_size=page_size)
        return await self.run_operation(
            self.sessions.op_sweep, parameters, self.operator
        )

    async def test_a_session_closed_while_swept_is_not_counted(self) -> None:
        self.now += 30 * DAY
        gone = AuthSessionNotFoundError.for_uid("x")
        storage = type(self.project.auth.storage.sessions)
        with mock.patch.object(storage, "_take", side_effect=gone):
            self.assertEqual(await self.sweep(), 0)
        self.assertEqual(await self.get_recorded(AuthActivityAction.EXPIRE), [])

    async def test_a_close_not_recorded_closes_nothing(self) -> None:
        await self.sign_in("a1")
        self.now += 30 * DAY
        storage = self.project.auth.storage.sessions
        for factory, parameters in (
            (self.sessions.op_revoke_all, OF_A1),
            (self.sessions.op_sweep, AuthSweepSessionsParameters()),
        ):
            with self.subTest(factory.cls.__name__):
                with mock.patch.object(
                    AuthMemoryActivitiesStorage, "_append", side_effect=OSError
                ):
                    with self.assertRaises(OSError):
                        await self.run_operation(factory, parameters, self.operator)
                self.assertEqual(len(await storage.get_all_open(None, 9)), 2)

    async def test_the_record_of_the_sign_ins_tells_no_token(self) -> None:
        revoked = await self.sessions.open("a1", "nickname")
        user = await self.sign_in("a1")
        await self.run_operation(self.sessions.op_revoke_others, None, user)
        self.now += HOUR
        await self.run_operation(self.project.auth.sign_out.op_sign_out, None, user)
        kept = await self.sessions.open("a1", "email_code")
        hashes = {s.token_hash for s in await self.get_all_open()}
        await self.sign_in("b1")
        open_, closed = [
            await self.run_operation(factory, parameters, self.operator)
            for factory, parameters in (
                (self.sessions.op_list, AuthListSessionsParameters(profile_uid="a1")),
                (
                    self.sessions.op_list_closed,
                    AuthListClosedSessionsParameters(profile_uid="a1"),
                ),
            )
        ]
        self.assertEqual(
            [(s.uid, s.method, s.close_reason) for s in open_],
            [(kept.session_uid, "email_code", None)],
        )
        self.assertEqual(  # the latest closed first
            [(s.close_reason, s.closed_at) for s in closed],
            [
                (AuthSessionCloseReason.SIGNED_OUT, NOW + HOUR),
                (AuthSessionCloseReason.REVOKED, NOW),
            ],
        )
        for secret in (revoked.token, kept.token, *hashes):
            self.assertNotIn(secret, repr((open_, closed)))

    async def get_all_open(self) -> tuple[AuthSessionRecord, ...]:
        return await self.project.auth.storage.sessions.get_all_open(None, 99)

    async def test_an_empty_archive_has_no_closed_session(self) -> None:
        closed = await self.run_operation(
            self.sessions.op_list_closed, AuthListClosedSessionsParameters(), ROOT
        )
        self.assertEqual(closed, ())

    async def test_each_operation_needs_its_flag(self) -> None:
        sessions, flags = self.sessions, AuthSessionsUnit.Flags
        user = await self.sign_in("a1")
        for factory, flag in (
            (sessions.op_list_own, flags.CAN_LIST_OWN),
            (sessions.op_revoke_own, flags.CAN_REVOKE_OWN),
            (sessions.op_revoke_others, flags.CAN_REVOKE_OWN),
            (sessions.op_list, flags.CAN_LIST),
            (sessions.op_list_closed, flags.CAN_LIST),
            (sessions.op_revoke_all, flags.CAN_REVOKE),
            (sessions.op_sweep, flags.CAN_SWEEP),
        ):
            with self.subTest(factory.cls.__name__):
                self.assertEqual(factory().get_permissions(), masks(flag))
                if flag not in (flags.CAN_LIST_OWN, flags.CAN_REVOKE_OWN):
                    with self.assertRaises(OperationPermissionsError):
                        await self.run_operation(factory, None, user)


NOVEMBER: t.Final = "202611010000"  # the slice of NOW


def create_session(uid: str, **values: t.Any) -> AuthSessionRecord:
    return AuthSessionRecord(
        uid=uid,
        profile_uid="a1",
        method="nickname",
        token_hash=f"hash of {uid}",
        opened_at=NOW,
        seen_at=NOW,
        **values,
    )


class SeededClosedSessionsStorage(AuthMonthlyMemoryClosedSessionsStorage):
    def __init__(self) -> None:
        super().__init__()
        self._slices[NOVEMBER] = AuthSlice(
            uid=NOVEMBER,
            since=datetime.datetime(2026, 11, 1, tzinfo=datetime.UTC),
            until=datetime.datetime(2026, 12, 1, tzinfo=datetime.UTC),
            count=0,
            location=NOVEMBER,
        )
        reasons = AuthSessionCloseReason.REVOKED, AuthSessionCloseReason.EXPIRED_IDLE
        self._records[NOVEMBER] = [
            create_session(f"s{n}", closed_at=NOW + n * HOUR, close_reason=reason)
            for n, reason in enumerate(reasons, 1)
        ]


class SeededSessionsStorage(AuthMonthlyMemorySessionsStorage):
    closed = Slot(SeededClosedSessionsStorage)

    def __init__(self) -> None:
        super().__init__()
        self._sessions["s3"] = create_session("s3")


class SeededStorage(AuthMonthlyMemoryStorage):
    sessions = Slot(SeededSessionsStorage)


class SeededAuthUnit(AuthMemoryUnit):
    storage = Slot(SeededStorage)


class SeededProject(AuthMemoryProject):
    """Of a1, s1 and s2 closed in November, s3 open."""

    auth = Slot(SeededAuthUnit)


class CommandsTestCase(CommandsMixin, ClockFixture):
    PROJECT = SeededProject

    @t.override
    def setUp(self) -> None:
        super().setUp()
        self.enterContext(mock.patch.dict(os.environ, clear=True))

    def test_the_sessions_of_a_profile_are_printed(self) -> None:
        noon = "2026-11-12T12:00:00+00:00"
        november = (
            f"{NOVEMBER}\t2026-11-01T00:00:00+00:00\t2026-12-01T00:00:00+00:00"
            f"\t2\t{NOVEMBER}\n"
        )
        for command, printed in (
            ("list a1", f"s3\tnickname\t{noon}\t{noon}\n"),
            (
                f"list-closed a1 --slice {NOVEMBER}",
                f"s2\tnickname\t{noon}\t{noon}"
                "\t2026-11-12T14:00:00+00:00\texpired_idle\n"
                f"s1\tnickname\t{noon}\t{noon}\t2026-11-12T13:00:00+00:00\trevoked\n",
            ),
            (f"list-closed --slice {NOVEMBER} --limit 0", ""),
            ("slices list", november),
            (f"slices delete {NOVEMBER}", november),
        ):
            with self.subTest(command):
                self.assertEqual(
                    self.run_project("auth", "sessions", *command.split()),
                    (0, printed),
                )

    def test_the_count_closed_is_printed_the_root_recorded(self) -> None:
        for command, later, action in (
            ("revoke-all a1", NOW, AuthActivityAction.REVOKE),
            ("sweep", NOW + 30 * DAY, AuthActivityAction.EXPIRE),
        ):
            self.now = later
            with (
                self.subTest(command),
                mock.patch.object(
                    AuthActivitiesUnit, "record", autospec=True
                ) as record,
            ):
                self.assertEqual(
                    self.run_project("auth", "sessions", *command.split()), (0, "1\n")
                )
                (call,) = record.call_args_list
                _, _, entity_uid, recorded, metadata = call.args
                self.assertEqual(
                    (entity_uid, recorded, metadata.caller.uid), ("s3", action, "cli")
                )
