"""
The cache in Redis against a real server: ``make integration``, ``coverage``
and ``installed-test`` start the one of ``docker-compose.yml`` and set
``INGOT_AUTH_TEST_REDIS_PORT``; skipped without it.
"""

import dataclasses
import datetime
import os
import typing as t
import unittest

from ingot_redis import RedisProject
from ingot_redis.logging import RedisLoggingUnit
from ingot_redis.settings import RedisSettingsUnit
from ingot_redis.settings.configs import RedisConfigs
from ingots.defaults.operations import Permissions
from ingots.puer import Slot
from ingots.testing import ProjectFixture, ProjectTestCase

from ingot_auth import AuthProject
from ingot_auth.__main__ import AuthMonthlyMemoryStorage
from ingot_auth.auth import AuthUnit
from ingot_auth.callers import AuthCaller
from ingot_auth.contrib.caches.redis import AuthRedisCache
from ingot_auth.contrib.dispatchers.memory import AuthMemoryDispatcher
from ingot_auth.logging import AuthLoggingUnit
from ingot_auth.methods import AuthMethodsUnit
from ingot_auth.settings import AuthConfigs, AuthSettingsUnit
from ingot_auth.storages import AuthSessionCloseReason
from ingot_auth.testing.contracts import (
    AuthAttemptsCacheContract,
    AuthCallersCacheContract,
    AuthSessionsCacheContract,
    create_session,
)
from ingot_auth.testing.methods import AuthTestingMethod, AuthTestingState

PORT = os.environ.get("INGOT_AUTH_TEST_REDIS_PORT")


class TstConfigs(AuthConfigs, RedisConfigs):
    pass


class TstSettingsUnit(AuthSettingsUnit, RedisSettingsUnit):
    configs = Slot(TstConfigs)


class TstLoggingUnit(AuthLoggingUnit, RedisLoggingUnit):
    project: "TstProject"


class TstMethodsUnit(AuthMethodsUnit):
    testing = Slot(AuthTestingMethod)


class TstAuthUnit(AuthUnit):
    storage = Slot(AuthMonthlyMemoryStorage)
    cache = Slot(AuthRedisCache)
    dispatcher = Slot(AuthMemoryDispatcher)
    methods = Slot(TstMethodsUnit)


class TstProject(AuthProject, RedisProject):
    settings = Slot(TstSettingsUnit)
    logging = Slot(TstLoggingUnit)
    auth = Slot(TstAuthUnit)


@unittest.skipUnless(PORT, "no Redis: run make integration")
class ServerMixin:
    """The server of the tests, its database empty for each."""

    server = ProjectFixture(
        TstProject,
        configs={"REDIS_DEFAULT_HOST": "127.0.0.1", "REDIS_DEFAULT_PORT": str(PORT)},
    )

    async def create_project(self) -> AuthProject:
        client = await self.server.redis.clients.default
        await client.client.flushdb()
        return self.server


class RedisAttemptsCacheTestCase(
    ServerMixin, AuthAttemptsCacheContract, ProjectTestCase
):
    async def test_the_state_is_kept_as_its_method_gives_it(self) -> None:
        attempts = self.project.auth.cache.attempts
        state = AuthTestingState(subject="al", code="123456", secret="s3cret")
        attempt = dataclasses.replace(self.create_attempt(), state=state)
        await attempts.put(attempt)
        self.assertEqual(await attempts.take("x"), attempt)

    async def test_an_attempt_is_json_under_the_prefix(self) -> None:
        await self.project.auth.cache.attempts.put(self.create_attempt())
        client = await self.server.redis.clients.default
        self.assertEqual(await client.client.keys(), [b"ingot_auth:attempt:x"])
        data = await client.client.get("ingot_auth:attempt:x")
        self.assertIn(b'"subject": "al"', t.cast(bytes, data))


class RedisSessionsCacheTestCase(
    ServerMixin, AuthSessionsCacheContract, ProjectTestCase
):
    async def test_a_closed_session_is_got_as_put(self) -> None:
        sessions = self.project.auth.cache.sessions
        now = datetime.datetime.now(datetime.UTC)
        session = dataclasses.replace(
            create_session(),
            closed_at=now,
            close_reason=AuthSessionCloseReason.SIGNED_OUT,
        )
        await sessions.put(session, now + datetime.timedelta(seconds=60))
        self.assertEqual(await sessions.get("h1"), session)


class RedisCallersCacheTestCase(ServerMixin, AuthCallersCacheContract, ProjectTestCase):
    async def test_a_root_caller_is_got_as_one(self) -> None:
        callers = self.project.auth.cache.callers
        caller = AuthCaller(
            uid="a1",
            permissions=Permissions(),
            is_root=True,
            session_uid="s1",
            profile_hash="h",
        )
        until = datetime.datetime.now(datetime.UTC) + datetime.timedelta(seconds=60)
        await callers.put("h1", "g1", caller, until)
        self.assertEqual(await callers.get("h1", "g1"), caller)
