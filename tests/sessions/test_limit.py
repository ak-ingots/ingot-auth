"""What a sign-in does over the limit of the sessions of a profile."""

import asyncio
import typing as t
import unittest
from unittest import mock

from ingots.puer import Slot

from ingot_auth.__main__ import AuthMemorySignInUnit, AuthMonthlyMemoryStorage
from ingot_auth.auth import AuthUnit
from ingot_auth.contrib.caches.memory import AuthMemoryCache
from ingot_auth.project import AuthProject
from ingot_auth.sessions import (
    AuthFixedLifetime,
    AuthNoLimit,
    AuthRefuseLimit,
    AuthSessionsLimitError,
    AuthSessionsUnit,
)
from ingot_auth.sign_in import AuthSignedIn
from ingot_auth.storages import AuthSessionCloseReason, AuthSessionNotFoundError
from ingot_auth.testing.methods import AuthTestingStart

from tests import find_activities, get_sessions
from tests.sessions import DAY, MINUTE, ClockFixture
from tests.sign_in.test_sign_in import SignInMixin, TstMethodsUnit, TstProject

EVICTED: t.Final = AuthSessionCloseReason.EVICTED


class RefusingSessionsUnit(AuthSessionsUnit):
    lifetime = Slot(AuthFixedLifetime)
    limit = Slot(AuthRefuseLimit)


class FreeSessionsUnit(AuthSessionsUnit):
    lifetime = Slot(AuthFixedLifetime)
    limit = Slot(AuthNoLimit)


# the limit of the unit in memory evicts, which no other extends
class LimitedAuthUnit(AuthUnit):
    storage = Slot(AuthMonthlyMemoryStorage)
    cache = Slot(AuthMemoryCache)
    methods = Slot(TstMethodsUnit)
    sign_in = Slot(AuthMemorySignInUnit)


class RefusingAuthUnit(LimitedAuthUnit):
    sessions = Slot(RefusingSessionsUnit)


class FreeAuthUnit(LimitedAuthUnit):
    sessions = Slot(FreeSessionsUnit)


class RefusingProject(AuthProject):
    auth = Slot(RefusingAuthUnit)


class FreeProject(AuthProject):
    auth = Slot(FreeAuthUnit)


class LimitTestCase(SignInMixin, ClockFixture, unittest.IsolatedAsyncioTestCase):
    """A profile signing in again and again, two sessions the limit."""

    async def set_up(self, project: AuthProject, limit: int = 2) -> None:
        self.project = project
        self.limit_to(limit)
        await self.start_sign_up(AuthTestingStart(subject="a@b.c"))
        identities = project.auth.storage.profiles.identities
        self.uid = await identities.find_uid("testing", "a@b.c")

    def limit_to(self, count: int) -> None:
        """``AUTH_SESSIONS_MAX``, as the operator restarting the server sets it."""
        configs = self.project.settings.configs
        values = {"AUTH_SESSIONS_MAX": count}
        self.enterContext(mock.patch.object(configs, "_configs_values", values))

    async def sign_in(self) -> AuthSignedIn:
        self.now += MINUTE  # each opens later
        result = await self.start(AuthTestingStart(subject="a@b.c"))
        assert isinstance(result, AuthSignedIn)
        return result

    async def get_reasons(self) -> list[AuthSessionCloseReason | None]:
        """The reason each session of the profile closed for, by its opening."""
        sessions = await get_sessions(self.project, self.uid)
        return [session.close_reason for session in sessions]

    async def get_actions(self) -> list[tuple[str, str]]:
        """The actions of the log on the sessions, each with its run."""
        records = await find_activities(self.project)
        return [
            (record.action, record.run_uid)
            for record in reversed(records)  # the newest first
            if record.entity_type == "auth.sessions"
        ]

    async def test_a_sign_in_over_the_limit_evicts_the_one_seen_longest_ago(
        self,
    ) -> None:
        await self.set_up(TstProject())
        sessions_unit = self.project.auth.sessions
        first, second = await self.sign_in(), await self.sign_in()
        for signed_in in (first, second):
            await sessions_unit.authenticate(signed_in.token)  # cached
        # seen: the fixed lifetime writes no time seen, a sliding one would
        await self.project.auth.storage.sessions.touch(
            first.session_uid, self.now + MINUTE
        )
        await self.sign_in()
        self.assertEqual(await self.get_reasons(), [None, EVICTED, None])
        with self.assertRaises(AuthSessionNotFoundError):
            await sessions_unit.authenticate(second.token)
        await sessions_unit.authenticate(first.token)
        actions = await self.get_actions()
        self.assertEqual(
            [a for a, _ in actions], [*["sign_in"] * 2, "evict", "sign_in"]
        )
        self.assertEqual(actions[2][1], actions[3][1])  # the run of the sign-in

    async def test_a_sign_in_cancelled_at_its_commit_forgets_the_evicted(self) -> None:
        await self.set_up(TstProject(), limit=1)
        first = await self.sign_in()
        await self.project.auth.sessions.authenticate(first.token)  # cached
        storage = type(self.project.auth.storage)
        commit = storage._commit

        async def commit_cancelled(*args: t.Any) -> None:
            await commit(*args)
            raise asyncio.CancelledError

        with (
            mock.patch.object(storage, "_commit", commit_cancelled),
            self.assertRaises(asyncio.CancelledError),
        ):
            await self.sign_in()
        with self.assertRaises(AuthSessionNotFoundError):
            await self.project.auth.sessions.authenticate(first.token)

    async def test_a_limit_is_one_at_least(self) -> None:
        await self.set_up(TstProject(), limit=0)
        await self.sign_in()
        self.assertEqual(await self.get_reasons(), [None])
        await self.sign_in()
        self.assertEqual(await self.get_reasons(), [EVICTED, None])
        self.limit_to(1)
        await self.sign_in()
        self.assertEqual(await self.get_reasons(), [EVICTED, EVICTED, None])

    async def test_a_lower_limit_evicts_down_to_it_at_the_next_sign_in(self) -> None:
        await self.set_up(TstProject(), limit=4)
        for _ in range(4):
            await self.sign_in()
        self.limit_to(2)
        self.assertEqual(await self.get_reasons(), [None] * 4)
        await self.sign_in()
        self.assertEqual(await self.get_reasons(), [EVICTED] * 3 + [None] * 2)

    async def test_an_expired_session_takes_no_room_and_is_left_open(self) -> None:
        await self.set_up(TstProject())
        await self.sign_in()
        self.now += 29 * DAY
        await self.sign_in()
        self.now += DAY  # the first one past its fixed lifetime of 30
        await self.sign_in()
        # closed by its request or the sweep, not by a sign-in
        self.assertEqual(await self.get_reasons(), [None, None, None])

    async def test_a_session_closed_meanwhile_is_not_evicted_again(self) -> None:
        await self.set_up(TstProject())
        for _ in range(2):
            await self.sign_in()
        storage_unit = self.project.auth.storage.sessions
        read = await storage_unit.get_open(self.uid)
        await storage_unit.close(read[0], AuthSessionCloseReason.REVOKED, self.now)
        with mock.patch.object(type(storage_unit), "_get_open", return_value=read):
            await self.sign_in()
        self.assertEqual(
            await self.get_reasons(), [AuthSessionCloseReason.REVOKED, None, None]
        )
        self.assertNotIn("evict", [a for a, _ in await self.get_actions()])

    async def test_a_sign_in_over_the_limit_is_refused_keeping_nothing(self) -> None:
        await self.set_up(RefusingProject())
        await self.sign_in()
        await self.sign_in()
        with self.assertRaises(AuthSessionsLimitError) as caught:
            await self.sign_in()
        self.assertEqual(caught.exception.count, 2)
        self.assertEqual(str(caught.exception), "as many open sessions as allowed: 2")
        self.assertEqual(await self.get_reasons(), [None, None])
        self.assertEqual(len(await self.get_actions()), 2)

    async def test_a_limit_of_none_refuses_all_but_the_first(self) -> None:
        await self.set_up(RefusingProject(), limit=0)
        await self.sign_in()
        with self.assertRaises(AuthSessionsLimitError):
            await self.sign_in()

    async def test_with_no_limit_a_sign_in_reads_no_session(self) -> None:
        await self.set_up(FreeProject())
        storage = type(self.project.auth.storage.sessions)
        with mock.patch.object(storage, "_get_open", side_effect=OSError):
            for _ in range(4):
                await self.sign_in()
        self.assertEqual(await self.get_reasons(), [None] * 4)
