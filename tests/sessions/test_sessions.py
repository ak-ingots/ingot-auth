"""A token turned into the caller of its session, by the cache or the storage."""

import hashlib
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import Permissions

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.caches import AuthCaller
from ingot_auth.contrib.storages.memory import AuthMemoryActivitiesStorage
from ingot_auth.profiles.hashes import build_profile_hash
from ingot_auth.sessions import AuthSessionExpiredError, AuthSessionsUnit
from ingot_auth.storages import (
    AuthMembership,
    AuthProfile,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
)

from tests import OWN, OperationsMixin, masks
from tests.sessions import DAY, NOW, SECOND, ClockFixture

ADMINS: t.Final = "auth.sessions.grp_admins"
ADMIN: t.Final[Permissions] = OWN | masks(
    AuthSessionsUnit.Flags.CAN_LIST,
    AuthSessionsUnit.Flags.CAN_REVOKE,
    AuthSessionsUnit.Flags.CAN_SWEEP,
    {"auth.sessions.slices": 1},  # to list them
)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class SessionsTestCase(OperationsMixin, ClockFixture, unittest.IsolatedAsyncioTestCase):
    """a1, in a group of the permissions, signed in."""

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.project = AuthMemoryProject()
        self.sessions = self.project.auth.sessions
        self.storage = self.project.auth.storage
        await self.storage.access.members.add(
            AuthMembership(group=ADMINS, profile_uid="a1")
        )
        opened = await self.sessions.open("a1", "nickname")
        self.opened, self.token = opened, opened.token

    async def close_elsewhere(self) -> None:
        """Closes the session as another process does, its cache not this one."""
        (session,) = await self.storage.sessions.get_open("a1")
        await self.storage.sessions.close(
            session, AuthSessionCloseReason.REVOKED, self.now
        )

    async def assert_forgotten(self) -> None:
        cache, token_hash = self.project.auth.cache, hash_token(self.token)
        digest = self.project.auth.access.groups.get_digest()
        self.assertIsNone(await cache.sessions.get(token_hash))
        self.assertIsNone(await cache.callers.get(token_hash, digest))

    async def test_a_token_gives_the_caller_of_its_session(self) -> None:
        (session,) = await self.storage.sessions.get_open("a1")
        self.assertEqual(
            (session.uid, session.method, session.opened_at),
            (self.opened.session_uid, "nickname", NOW),
        )
        self.assertEqual(
            await self.sessions.authenticate(self.token),
            AuthCaller(
                uid="a1",
                session_uid=session.uid,
                permissions=ADMIN,
                profile_hash=build_profile_hash({}, ADMIN, ()),
            ),
        )

    async def test_the_token_is_random_and_kept_by_its_hash_alone(self) -> None:
        # the version, the region of the process, 256 bits in base64
        self.assertRegex(self.token, r"\A1\.0\.[A-Za-z0-9_-]{43}\Z")
        again = await self.sessions.open("a1", "nickname")
        self.assertNotEqual(self.token, again.token)
        session = await self.storage.sessions.find(hash_token(self.token))
        for shown in (repr(session), repr(self.opened)):
            self.assertNotIn(self.token, shown)

    async def test_what_is_no_token_is_not_found_and_not_told(self) -> None:
        # the public uid of a session and the hash kept authenticate no one
        for token in ("", "unknown", self.opened.session_uid, hash_token(self.token)):
            with self.subTest(token=token):
                with self.assertRaises(AuthSessionNotFoundError) as error:
                    await self.sessions.authenticate(token)
                self.assertNotIn(token or self.token, str(error.exception))

    async def test_a_session_past_its_lifetime_expires_and_closes(self) -> None:
        await self.sessions.authenticate(self.token)  # cached
        self.now += 30 * DAY
        with self.assertRaises(AuthSessionExpiredError) as error:
            await self.sessions.authenticate(self.token)
        self.assertEqual(
            error.exception.reason, AuthSessionCloseReason.EXPIRED_ABSOLUTE
        )
        self.assertEqual(await self.storage.sessions.get_open("a1"), ())
        await self.assert_forgotten()
        with self.assertRaises(AuthSessionNotFoundError):
            await self.sessions.authenticate(self.token)

    async def test_a_session_expiring_stays_open_unless_it_is_recorded(self) -> None:
        self.now += 30 * DAY
        with mock.patch.object(
            AuthMemoryActivitiesStorage, "_append", side_effect=OSError
        ):
            with self.assertRaises(OSError):
                await self.sessions.authenticate(self.token)
        self.assertEqual(len(await self.storage.sessions.get_open("a1")), 1)

    async def test_a_session_closed_while_it_expires_is_expired_alike(self) -> None:
        self.now += 30 * DAY
        closed = AuthSessionNotFoundError.for_uid("s1")
        with mock.patch.object(
            type(self.storage.sessions), "_take", side_effect=closed
        ):
            with self.assertRaises(AuthSessionExpiredError):
                await self.sessions.authenticate(self.token)

    async def test_a_cached_session_past_its_lifetime_is_found_again(self) -> None:
        self.project.settings.configs.apply({"AUTH_SESSION_CACHE_TTL": 90 * 86400})
        await self.sessions.authenticate(self.token)
        await self.close_elsewhere()
        self.now += 30 * DAY
        with self.assertRaises(AuthSessionNotFoundError):
            await self.sessions.authenticate(self.token)
        await self.assert_forgotten()

    async def test_a_cached_request_reads_nothing_from_the_storage(self) -> None:
        caller = await self.sessions.authenticate(self.token)
        with (
            mock.patch.object(
                type(self.storage.sessions), "_find", side_effect=OSError
            ),
            mock.patch.object(
                type(self.storage.access.members), "_get_groups", side_effect=OSError
            ),
        ):
            self.assertEqual(await self.sessions.authenticate(self.token), caller)

    async def test_what_changed_past_the_operations_shows_past_the_ttl(self) -> None:
        await self.sessions.authenticate(self.token)
        await self.storage.access.members.remove(
            AuthMembership(group=ADMINS, profile_uid="a1")
        )
        self.now += 299 * SECOND
        caller = await self.sessions.authenticate(self.token)
        self.assertEqual(caller.permissions, ADMIN)
        self.now += SECOND
        caller = await self.sessions.authenticate(self.token)
        self.assertEqual(caller.permissions, OWN)
        await self.close_elsewhere()
        self.now += 299 * SECOND
        await self.sessions.authenticate(self.token)
        self.now += SECOND
        with self.assertRaises(AuthSessionNotFoundError):
            await self.sessions.authenticate(self.token)

    async def test_a_change_of_the_groups_of_a_user_shows_on_its_next_request(
        self,
    ) -> None:
        await self.storage.profiles.create(AuthProfile(uid="a1", created_at=NOW))
        await self.storage.access.members.add(
            AuthMembership(group=ADMINS, profile_uid="b2")
        )
        tokens = [self.token, (await self.sessions.open("a1", "nickname")).token]
        other = (await self.sessions.open("b2", "nickname")).token
        for token in (*tokens, other):
            await self.sessions.authenticate(token)
        members = self.project.auth.access.members
        membership = AuthMembership(group=ADMINS, profile_uid="a1")
        for factory, permissions in ((members.op_remove, OWN), (members.op_add, ADMIN)):
            await self.run_operation(factory, membership)
            for token in tokens:  # signed in still
                caller = await self.sessions.authenticate(token)
                self.assertEqual(caller.permissions, permissions)
        with mock.patch.object(
            type(self.storage.access.members), "_get_groups", side_effect=OSError
        ):
            await self.sessions.authenticate(other)  # not forgotten

    async def test_a_caller_formed_by_other_groups_is_formed_again(self) -> None:
        await self.sessions.authenticate(self.token)
        await self.storage.access.members.remove(
            AuthMembership(group=ADMINS, profile_uid="a1")
        )
        groups = type(self.project.auth.access.groups)
        with mock.patch.object(groups, "get_digest", return_value="deployed"):
            caller = await self.sessions.authenticate(self.token)
        self.assertEqual(caller.permissions, OWN)
