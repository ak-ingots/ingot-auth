"""How long a session lives, by the strategy of the project."""

import typing as t
import unittest

from ingots.puer import Slot

from ingot_auth import AuthProject
from ingot_auth.__main__ import AuthMemorySignInUnit, AuthMonthlyMemoryStorage
from ingot_auth.auth import AuthUnit
from ingot_auth.contrib.caches.memory import AuthMemoryCache
from ingot_auth.sessions import (
    AuthFixedLifetime,
    AuthSessionExpiredError,
    AuthSessionsUnit,
    AuthSlidingFixedLifetime,
    AuthSlidingLifetime,
    BaseAuthSessionLifetime,
    BaseAuthSessionsLimit,
)
from ingot_auth.storages import (
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
    AuthSessionRecord,
)

from tests.sessions import MINUTE, NOW, SECOND, ClockFixture

IDLE: t.Final = AuthSessionCloseReason.EXPIRED_IDLE
ABSOLUTE: t.Final = AuthSessionCloseReason.EXPIRED_ABSOLUTE


class LifetimesUnit(AuthSessionsUnit):
    """The strategies side by side, the sliding one that of the project."""

    lifetime = Slot(AuthSlidingLifetime)
    fixed = Slot(AuthFixedLifetime)
    both = Slot(AuthSlidingFixedLifetime)


class SlidingAuthUnit(AuthUnit):
    storage = Slot(AuthMonthlyMemoryStorage)
    cache = Slot(AuthMemoryCache)
    sessions = Slot(LifetimesUnit)
    sign_in = Slot(AuthMemorySignInUnit)


class SlidingProject(AuthProject):
    auth = Slot(SlidingAuthUnit)


class LifetimesTestCase(unittest.TestCase):
    def test_a_session_expires_at_the_end_of_its_ttl(self) -> None:
        project = SlidingProject()
        project.settings.configs.apply(
            {"AUTH_SESSION_TTL": 7200, "AUTH_SESSION_IDLE_TTL": 1800}
        )
        strategies_unit = project.auth.sessions
        for lifetime, seen, asked, reason in (
            (strategies_unit.fixed, 0, 7199, None),
            (strategies_unit.fixed, 7000, 7200, ABSOLUTE),
            (strategies_unit.lifetime, 0, 1799, None),
            (strategies_unit.lifetime, 0, 1800, IDLE),
            (strategies_unit.lifetime, 9000, 9001, None),
            (strategies_unit.both, 5000, 6799, None),
            (strategies_unit.both, 5000, 6800, IDLE),
            (strategies_unit.both, 7000, 7199, None),
            (strategies_unit.both, 7000, 7200, ABSOLUTE),
        ):
            with self.subTest(type(lifetime).__name__, seen=seen, asked=asked):
                session = create_session(seen)
                self.assertIs(lifetime.check(session, NOW + asked * SECOND), reason)

    def test_a_time_seen_is_due_once_an_interval_unless_fixed(self) -> None:
        project = SlidingProject()
        project.settings.configs.apply({"AUTH_SESSION_TOUCH_INTERVAL": 60})
        strategies_unit = project.auth.sessions
        for lifetime, dues in (
            (strategies_unit.fixed, (False, False)),
            (strategies_unit.lifetime, (False, True)),
            (strategies_unit.both, (False, True)),
        ):
            for seconds, is_due in zip((59, 60), dues):
                with self.subTest(type(lifetime).__name__, seconds=seconds):
                    now = NOW + seconds * SECOND
                    self.assertIs(lifetime.is_touch_due(create_session(0), now), is_due)

    def test_the_sessions_take_no_strategy_by_default(self) -> None:
        self.assertIs(AuthSessionsUnit.lifetime.cls, BaseAuthSessionLifetime)
        self.assertIs(AuthSessionsUnit.limit.cls, BaseAuthSessionsLimit)


def create_session(seen: int) -> AuthSessionRecord:
    """A session opened at ``NOW``, seen that many seconds after."""
    return AuthSessionRecord(
        uid="s1",
        profile_uid="a1",
        method="nickname",
        token_hash="h1",
        opened_at=NOW,
        seen_at=NOW + seen * SECOND,
    )


class SlidingTestCase(ClockFixture, unittest.IsolatedAsyncioTestCase):
    """A session of an idle TTL of an hour, its time seen written every 5 minutes."""

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.project = SlidingProject()
        self.sessions = self.project.auth.sessions
        self.storage = self.project.auth.storage.sessions
        self.token = (await self.sessions.open("a1", "nickname")).token

    async def test_a_session_used_lives_on_till_it_is_idle(self) -> None:
        for minutes in (50, 100, 150):
            self.now = NOW + minutes * MINUTE
            await self.sessions.authenticate(self.token)
        self.now += 60 * MINUTE
        with self.assertRaises(AuthSessionExpiredError) as error:
            await self.sessions.authenticate(self.token)
        self.assertEqual(error.exception.reason, IDLE)

    async def test_the_time_seen_is_written_once_an_interval(self) -> None:
        for minutes, seen in ((3, 0), (6, 6), (9, 6), (12, 12)):
            self.now = NOW + minutes * MINUTE
            await self.sessions.authenticate(self.token)
            (session,) = await self.storage.get_open("a1")
            self.assertEqual(session.seen_at, NOW + seen * MINUTE)
            # the cache has it too, not to write it again on the next request
            self.assertEqual(
                await self.project.auth.cache.sessions.get(session.token_hash), session
            )

    async def test_a_cached_session_seen_by_another_process_lives(self) -> None:
        self.project.settings.configs.apply({"AUTH_SESSION_CACHE_TTL": 86400})
        caller = await self.sessions.authenticate(self.token)
        await self.storage.touch(caller.session_uid, NOW + 50 * MINUTE)
        self.now += 70 * MINUTE
        self.assertEqual(await self.sessions.authenticate(self.token), caller)

    async def test_a_session_revoked_before_it_is_seen_is_forgotten(self) -> None:
        self.project.settings.configs.apply({"AUTH_SESSION_CACHE_TTL": 86400})
        await self.sessions.authenticate(self.token)
        (session,) = await self.storage.get_open("a1")
        await self.storage.close(session, AuthSessionCloseReason.REVOKED, self.now)
        self.now += 10 * MINUTE  # its time seen due, the cache not over
        with self.assertRaises(AuthSessionNotFoundError):
            await self.sessions.authenticate(self.token)
        self.assertIsNone(
            await self.project.auth.cache.sessions.get(session.token_hash)
        )
