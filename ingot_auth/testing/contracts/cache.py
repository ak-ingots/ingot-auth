"""The contract of a cache: what a backend guarantees, whatever it runs on."""

__all__ = (
    "AuthAttemptsCacheContract",
    "AuthCallersCacheContract",
    "AuthRegistriesCacheContract",
    "AuthSessionsCacheContract",
)

import asyncio
import datetime
import typing as t

from ingots.defaults.operations import Permissions

from ingot_auth.access.groups import (
    AuthGroupsUnit,
)
from ingot_auth.caches import (
    AuthAttempt,
    AuthAttemptNotFoundError,
    AuthAttrCodec,
    AuthCaller,
    AuthSessionAttrCodec,
    AuthSessionPresetBindingCodec,
    AuthSessionPresetCodec,
    AuthTagCodec,
)
from ingot_auth.storages import (
    AuthAttr,
    AuthAttrType,
    AuthSessionAttr,
    AuthSessionAttrSource,
    AuthSessionPreset,
    AuthSessionPresetBinding,
    AuthTag,
)
from ingot_auth.testing.methods import AuthTestingState

from .base import BaseAuthContract
from .sessions import create_session

CALLER: t.Final = AuthCaller(
    uid="a1",
    session_uid="s1",
    permissions=Permissions({"auth.access.groups": AuthGroupsUnit.Flags.CAN_READ}),
    profile_hash="9f86d0",
)


class AuthAttemptsCacheContract(BaseAuthContract):
    """
    The attempts of a cache. A state of a method is kept as it is given,
    that of :class:`~ingot_auth.testing.methods.AuthTestingMethod` here: a
    cache out of the process, which takes it as plain values from its
    method, runs on a project whose methods bind it in the slot ``testing``.
    """

    def create_attempt(
        self, attempt_uid: str = "x", expires_in: float = 60, failures: int = 0
    ) -> AuthAttempt:
        """An attempt expiring in ``expires_in`` seconds."""
        now = datetime.datetime.now(datetime.UTC)
        return AuthAttempt(
            uid=attempt_uid,
            flow="sign_up",
            method="testing",
            state=AuthTestingState(subject="al", code="123456", secret=None),
            attr_values={1: "iPhone"},
            expires_at=now + datetime.timedelta(seconds=expires_in),
            failures=failures,
        )

    async def test_an_attempt_is_taken_as_put(self) -> None:
        attempts = self.project.auth.cache.attempts
        attempt = self.create_attempt()
        await attempts.put(attempt)
        self.assertEqual(await attempts.take("x"), attempt)

    async def test_an_attempt_is_taken_once(self) -> None:
        attempts = self.project.auth.cache.attempts
        await attempts.put(self.create_attempt())
        await attempts.take("x")
        with self.assertRaises(AuthAttemptNotFoundError):
            await attempts.take("x")

    async def test_an_unknown_attempt_is_not_found(self) -> None:
        with self.assertRaises(AuthAttemptNotFoundError):
            await self.project.auth.cache.attempts.take("x")

    async def test_an_expired_attempt_is_not_found(self) -> None:
        attempts = self.project.auth.cache.attempts
        await attempts.put(self.create_attempt(expires_in=-1))
        with self.assertRaises(AuthAttemptNotFoundError):
            await attempts.take("x")

    async def test_putting_again_replaces_it(self) -> None:
        attempts = self.project.auth.cache.attempts
        await attempts.put(self.create_attempt())
        again = self.create_attempt(failures=1)
        await attempts.put(again)
        self.assertEqual(await attempts.take("x"), again)

    async def test_of_concurrent_takes_one_wins(self) -> None:
        attempts = self.project.auth.cache.attempts
        await attempts.put(self.create_attempt())
        results = await asyncio.gather(
            attempts.take("x"), attempts.take("x"), return_exceptions=True
        )
        taken = [r for r in results if isinstance(r, AuthAttempt)]
        self.assertEqual(len(taken), 1, results)


class AuthSessionsCacheContract(BaseAuthContract):
    """The sessions of a cache, by the hashes of their tokens."""

    async def test_a_session_is_got_as_put(self) -> None:
        sessions = self.project.auth.cache.sessions
        session = create_session()
        await sessions.put(session, in_seconds(60))
        self.assertEqual(await sessions.get("h1"), session)

    async def test_a_session_missed_is_none(self) -> None:
        sessions = self.project.auth.cache.sessions
        await sessions.put(create_session(), in_seconds(60))
        self.assertIsNone(await sessions.get("h2"))

    async def test_an_expired_session_is_none(self) -> None:
        sessions = self.project.auth.cache.sessions
        await sessions.put(create_session(), in_seconds(-1))
        self.assertIsNone(await sessions.get("h1"))

    async def test_a_forgotten_session_is_none(self) -> None:
        sessions = self.project.auth.cache.sessions
        await sessions.put(create_session(), in_seconds(60))
        await sessions.forget("h1")
        await sessions.forget("h2")
        self.assertIsNone(await sessions.get("h1"))


class AuthCallersCacheContract(BaseAuthContract):
    """
    The callers of a cache, by the hashes of the tokens of their sessions and
    the digests of the groups they were formed by.
    """

    async def test_a_caller_is_got_as_put(self) -> None:
        callers = self.project.auth.cache.callers
        await callers.put("h1", "g1", CALLER, in_seconds(60))
        self.assertEqual(await callers.get("h1", "g1"), CALLER)

    async def test_a_caller_missed_is_none(self) -> None:
        callers = self.project.auth.cache.callers
        await callers.put("h1", "g1", CALLER, in_seconds(60))
        self.assertIsNone(await callers.get("h2", "g1"))

    async def test_a_caller_of_other_groups_is_none(self) -> None:
        callers = self.project.auth.cache.callers
        await callers.put("h1", "g1", CALLER, in_seconds(60))
        self.assertIsNone(await callers.get("h1", "g2"))

    async def test_an_expired_caller_is_none(self) -> None:
        callers = self.project.auth.cache.callers
        await callers.put("h1", "g1", CALLER, in_seconds(-1))
        self.assertIsNone(await callers.get("h1", "g1"))

    async def test_a_forgotten_caller_is_none(self) -> None:
        callers = self.project.auth.cache.callers
        await callers.put("h1", "g1", CALLER, in_seconds(60))
        await callers.put("h2", "g1", CALLER, in_seconds(60))
        await callers.forget("h1", "g1")
        await callers.forget("h3", "g1")
        self.assertIsNone(await callers.get("h1", "g1"))
        self.assertEqual(await callers.get("h2", "g1"), CALLER)


def in_seconds(seconds: float) -> datetime.datetime:
    """The time in that many seconds."""
    return datetime.datetime.now(datetime.UTC) + datetime.timedelta(seconds=seconds)


class AuthRegistriesCacheContract(BaseAuthContract):
    """
    The registries of a cache, each whole by its key: got as put, every kind
    of item by its codec; none missed, expired or forgotten.
    """

    async def test_each_registry_is_got_as_put(self) -> None:
        registries = self.project.auth.cache.registries
        tags = (AuthTag(uid=1, name="beta"), AuthTag(uid=2, name="vip"))
        attrs = (AuthAttr(uid=1, name="level", type=AuthAttrType.INT),)
        session_attrs = (
            AuthSessionAttr(
                uid=1,
                name="device",
                type=AuthAttrType.STR,
                source=AuthSessionAttrSource.CLIENT,
            ),
        )
        presets = (AuthSessionPreset(uid=1, name="sign_in"),)
        bindings = (AuthSessionPresetBinding(preset_uid=1, attr_uid=1, required=True),)
        await registries.put("tags", AuthTagCodec, tags, in_seconds(60))
        await registries.put("attrs", AuthAttrCodec, attrs, in_seconds(60))
        await registries.put(
            "session_attrs", AuthSessionAttrCodec, session_attrs, in_seconds(60)
        )
        await registries.put("presets", AuthSessionPresetCodec, presets, in_seconds(60))
        await registries.put(
            "bindings", AuthSessionPresetBindingCodec, bindings, in_seconds(60)
        )
        self.assertEqual(await registries.get("tags", AuthTagCodec), tags)
        self.assertEqual(await registries.get("attrs", AuthAttrCodec), attrs)
        self.assertEqual(
            await registries.get("session_attrs", AuthSessionAttrCodec),
            session_attrs,
        )
        self.assertEqual(
            await registries.get("presets", AuthSessionPresetCodec), presets
        )
        self.assertEqual(
            await registries.get("bindings", AuthSessionPresetBindingCodec), bindings
        )

    async def test_an_empty_registry_is_kept_empty(self) -> None:
        registries = self.project.auth.cache.registries
        await registries.put("tags", AuthTagCodec, (), in_seconds(60))
        self.assertEqual(await registries.get("tags", AuthTagCodec), ())

    async def test_a_registry_missed_is_none(self) -> None:
        registries = self.project.auth.cache.registries
        self.assertIsNone(await registries.get("tags", AuthTagCodec))

    async def test_an_expired_registry_is_none(self) -> None:
        registries = self.project.auth.cache.registries
        tags = (AuthTag(uid=1, name="beta"),)
        await registries.put("tags", AuthTagCodec, tags, in_seconds(-1))
        self.assertIsNone(await registries.get("tags", AuthTagCodec))

    async def test_a_forgotten_registry_is_none(self) -> None:
        registries = self.project.auth.cache.registries
        tags = (AuthTag(uid=1, name="beta"),)
        await registries.put("tags", AuthTagCodec, tags, in_seconds(60))
        await registries.forget("tags")
        await registries.forget("attrs")
        self.assertIsNone(await registries.get("tags", AuthTagCodec))
