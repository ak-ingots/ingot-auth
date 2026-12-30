"""
The storage in MongoDB against a real server: ``make integration``, ``coverage``
and ``installed-test`` start the one of ``docker-compose.yml`` and set
``INGOT_AUTH_TEST_PORT``; skipped without it.
"""

import asyncio
import dataclasses
import datetime
import os
import typing as t
import unittest
from unittest import mock

from ingot_pymongo import MongoDbProject
from ingot_pymongo.logging import MongoDbLoggingUnit
from ingot_pymongo.settings import MongoDbSettingsUnit
from ingot_pymongo.settings.configs import MongoDbConfigs
from ingots.puer import Slot
from ingots.testing import ProjectFixture, ProjectTestCase
from pymongo.errors import (
    OperationFailure,
    ServerSelectionTimeoutError,
)

from ingot_auth import AuthProject
from ingot_auth.__main__ import AuthMemorySessionsUnit
from ingot_auth.auth import AuthUnit
from ingot_auth.contrib.caches.memory import AuthMemoryCache
from ingot_auth.contrib.storages.mongodb import (
    AuthMongoDbActivitiesStorage,
    AuthMongoDbClosedSessionsStorage,
    AuthMongoDbProfilesStorage,
    AuthMongoDbSessionsStorage,
    AuthMongoDbStorage,
)
from ingot_auth.logging import AuthLoggingUnit
from ingot_auth.sessions import AuthRevokeAllSessionsParameters
from ingot_auth.settings import AuthConfigs, AuthSettingsUnit
from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthClosedSessionQuery,
    AuthIdentity,
    AuthIdentityNotFoundError,
    AuthMembership,
    AuthMonthlySlicing,
    AuthPin,
    AuthPinNotFoundError,
    AuthProfile,
    AuthProfileNotFoundError,
    AuthSecretNotFoundError,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
    AuthSignUpRecord,
    AuthSignUpRecordNotFoundError,
)
from ingot_auth.testing.contracts import (
    AuthActivitiesStorageContract,
    AuthIdentitiesStorageContract,
    AuthMembersStorageContract,
    AuthPinsStorageContract,
    AuthProfilesStorageContract,
    AuthSecretsStorageContract,
    AuthSessionsStorageContract,
    AuthSignUpRecordsStorageContract,
    AuthStorageTransactionsContract,
    create_record,
    create_session,
)

from tests import OperationsMixin, find_activities

PORT = os.environ.get("INGOT_AUTH_TEST_PORT")


NOW: t.Final = datetime.datetime(2026, 11, 9, tzinfo=datetime.UTC)
NOVEMBER = "202611010000"
MISSED = (
    AuthProfileNotFoundError,
    AuthSecretNotFoundError,
    AuthPinNotFoundError,
    AuthIdentityNotFoundError,
    AuthSessionNotFoundError,
    AuthSignUpRecordNotFoundError,
)


class TstConfigs(AuthConfigs, MongoDbConfigs):
    pass


class TstSettingsUnit(AuthSettingsUnit, MongoDbSettingsUnit):
    configs = Slot(TstConfigs)


class TstLoggingUnit(AuthLoggingUnit, MongoDbLoggingUnit):
    project: "TstProject"


class TstActivitiesStorage(AuthMongoDbActivitiesStorage):
    slicing = Slot(AuthMonthlySlicing)


class TstClosedSessionsStorage(AuthMongoDbClosedSessionsStorage):
    slicing = Slot(AuthMonthlySlicing)


class TstSessionsStorage(AuthMongoDbSessionsStorage):
    closed = Slot(TstClosedSessionsStorage)


class TstStorage(AuthMongoDbStorage):
    sessions = Slot(TstSessionsStorage)
    activities = Slot(TstActivitiesStorage)


class TstAuthUnit(AuthUnit):
    storage = Slot(TstStorage)
    cache = Slot(AuthMemoryCache)
    sessions = Slot(AuthMemorySessionsUnit)


class TstProject(AuthProject, MongoDbProject):
    settings = Slot(TstSettingsUnit)
    logging = Slot(TstLoggingUnit)
    auth = Slot(TstAuthUnit)


@unittest.skipUnless(PORT, "no MongoDB: run make integration")
class ServerMixin:
    """The server of the tests, its database empty for each."""

    server = ProjectFixture(
        TstProject,
        configs={
            "MONGODB_DEFAULT_HOST": "127.0.0.1",
            "MONGODB_DEFAULT_PORT": str(PORT),
            "MONGODB_DEFAULT_SERVER_SELECTION_TIMEOUT": "5",
        },
    )

    async def create_project(self) -> AuthProject:
        client = await self.server.mongodb.clients.default
        await client.client.drop_database("ingot_auth")
        return self.server


class MongoDbStorageTransactionsTestCase(
    ServerMixin, AuthStorageTransactionsContract, ProjectTestCase
):
    pass


class MongoDbConflictsTestCase(unittest.TestCase):
    def test_a_conflict_is_told_by_its_label_no_connection_lost(self) -> None:
        storage_unit = TstStorage()
        label = {"errorLabels": ["TransientTransactionError"]}
        lost = ServerSelectionTimeoutError("no server")
        lost._add_error_label("TransientTransactionError")  # as the driver does
        for error, is_conflict in (
            (OperationFailure("a write conflict", 112, label), True),
            (OperationFailure("a document refused", 121), False),
            (lost, False),
            (LookupError(), False),
        ):
            with self.subTest(error=error):
                self.assertIs(storage_unit._is_conflict(error), is_conflict)


class MongoDbOperationsTestCase(OperationsMixin, ServerMixin, ProjectTestCase):
    """Operations of the auth at once, whose writes meet on the server."""

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.project = await self.create_project()
        self.sessions = self.project.auth.sessions
        await self.project.auth.storage.profiles.create(
            AuthProfile(uid="a1", created_at=NOW)
        )

    async def test_every_session_is_revoked_though_another_request_closes_them(
        self,
    ) -> None:
        for _ in range(5):
            for _ in range(4):
                await self.sessions.open("a1", "nickname")
            revoke = AuthRevokeAllSessionsParameters(profile_uid="a1")
            counts = await asyncio.gather(
                *(
                    self.run_operation(self.sessions.op_revoke_all, revoke)
                    for _ in range(2)
                )
            )
            self.assertEqual(sum(counts), 4)
            storage_unit = self.project.auth.storage.sessions
            self.assertEqual(await storage_unit.get_open("a1"), ())
        query = AuthActivityQuery(action=AuthActivityAction.REVOKE)
        records = await find_activities(self.project, query)
        self.assertEqual(len({record.entity_uid for record in records}), len(records))

    async def test_a_membership_added_twice_at_once_is_kept(self) -> None:
        members_unit = self.project.auth.access.members
        for group in ("auth.sessions.grp_admins", "auth.activities.grp_auditors"):
            membership = AuthMembership(group=group, profile_uid="a1")
            await asyncio.gather(
                *(self.run_operation(members_unit.op_add, membership) for _ in range(2))
            )
            groups = await self.run_operation(members_unit.op_list_groups, "a1")
            self.assertIn(group, groups)


class MongoDbLockTestCase(ServerMixin, ProjectTestCase):
    async def test_a_begin_cancelled_leaves_the_profile_free(self) -> None:
        project = await self.create_project()
        storage_unit = project.auth.storage
        await storage_unit.profiles.create(AuthProfile(uid="a1", created_at=NOW))
        lock = AuthMongoDbProfilesStorage._mongodb_lock

        async def lock_cancelled(*args: t.Any) -> None:
            await lock(*args)
            raise asyncio.CancelledError

        with (
            mock.patch.object(
                AuthMongoDbProfilesStorage, "_mongodb_lock", lock_cancelled
            ),
            self.assertRaises(asyncio.CancelledError),
        ):
            await storage_unit.begin(owner="a1")
        async with storage_unit.transaction(owner="a1", is_waiting=False):
            pass

    async def test_an_identity_refused_for_another_reason_is_no_conflict(self) -> None:
        project = await self.create_project()
        collection = mock.AsyncMock()
        collection.insert_one.side_effect = OperationFailure("a document refused", 121)
        identities = project.auth.storage.profiles.identities
        with (
            mock.patch.object(
                type(identities), "_mongodb_get_collection", return_value=collection
            ),
            self.assertRaises(OperationFailure),
        ):
            await identities.create(
                AuthIdentity(kind="nickname", value="al", profile_uid="a1")
            )


class MongoDbQueriesTestCase(ServerMixin, ProjectTestCase):
    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.project = await self.create_project()

    async def read(self) -> dict[str, object]:
        """What each storage tells of the profile a1."""
        storage_unit = self.project.auth.storage
        profiles_unit, sessions_unit = storage_unit.profiles, storage_unit.sessions
        secrets = await profiles_unit.get_secrets("a1")
        read: dict[str, object] = {
            "attrs": await profiles_unit.get_attr_values("a1", {"app.level": int}),
            "secrets": (secrets.password, secrets.pin),
            "identities": await profiles_unit.identities.get_of("a1"),
            "groups": await storage_unit.access.members.get_groups("a1"),
            "members": await storage_unit.access.members.get_uids("app.grp_admins"),
            "open": [session.uid for session in await sessions_unit.get_open("a1")],
            "all_open": [s.uid for s in await sessions_unit.get_all_open(None, 10)],
            "closed": [
                session.uid
                for session in await sessions_unit.closed.find(
                    NOVEMBER, AuthClosedSessionQuery()
                )
            ],
            "log": [
                record.entity_uid
                for record in await storage_unit.activities.find(
                    NOVEMBER, AuthActivityQuery()
                )
            ],
        }
        calls: dict[str, t.Awaitable[object]] = {
            "profile": profiles_unit.get("a1"),
            "password": profiles_unit.secrets.get("a1"),
            "pin": profiles_unit.pins.get("a1"),
            "identity": profiles_unit.identities.find_uid("nickname", "al"),
            "session": sessions_unit.find("h2"),
            "sign_up": storage_unit.sign_up.records.get("a1"),
        }
        for name, call in calls.items():
            try:
                read[name] = await call
            except MISSED:
                read[name] = None
        return read

    async def test_every_query_is_of_the_transaction(self) -> None:
        """A query out of it sees nothing of it, and a write is not undone."""
        storage_unit = self.project.auth.storage
        profiles_unit, members = storage_unit.profiles, storage_unit.access.members
        admins = AuthMembership(group="app.grp_admins", profile_uid="a1")
        left = AuthMembership(group="app.grp_left", profile_uid="a1")
        for archive_unit in (storage_unit.activities, storage_unit.sessions.closed):
            await archive_unit.prepare(NOW)
        before = await self.read()
        self.assertEqual(
            {name for name, value in before.items() if value},
            {"secrets"},  # a pair of none
        )
        with self.assertRaises(ZeroDivisionError):
            async with storage_unit.transaction(owner="a1"):
                await profiles_unit.create(AuthProfile(uid="a1", created_at=NOW))
                await profiles_unit.set_attr_value("a1", "app.level", 7)
                await profiles_unit.secrets.put("a1", "old")
                await profiles_unit.secrets.replace("a1", "old", "hash")
                await profiles_unit.pins.put("a1", "pin")
                await profiles_unit.pins.add_failure("a1")
                await profiles_unit.pins.reset_failures("a1")
                await profiles_unit.pins.add_failure("a1")
                identity = AuthIdentity(kind="nickname", value="al", profile_uid="a1")
                await profiles_unit.identities.create(identity)
                for membership in (admins, left):
                    await members.add(membership)
                await members.remove(left)
                closed, kept = create_session("s1", "h1"), create_session("s2", "h2")
                for session in (closed, kept):
                    await storage_unit.sessions.open(session)
                await storage_unit.sessions.touch("s2", NOW)
                await storage_unit.sessions.close(
                    closed, AuthSessionCloseReason.REVOKED, NOW
                )
                record = AuthSignUpRecord(
                    uid="a1", method="nickname", signed_up_at=NOW, context={}
                )
                await storage_unit.sign_up.records.add(record)
                await storage_unit.activities.append(
                    NOW, create_record(entity_uid="a1")
                )
                pin = AuthPin(secret="pin", failures=1)
                self.assertEqual(
                    await self.read(),
                    {
                        "profile": AuthProfile(uid="a1", created_at=NOW),
                        "attrs": {"app.level": 7},
                        "secrets": ("hash", pin),
                        "password": "hash",
                        "pin": pin,
                        "identities": (identity,),
                        "identity": "a1",
                        "groups": ("app.grp_admins",),
                        "members": ("a1",),
                        "open": ["s2"],
                        "all_open": ["s2"],
                        "session": dataclasses.replace(kept, seen_at=NOW),
                        "closed": ["s1"],
                        "sign_up": record,
                        "log": ["a1"],
                    },
                )
                await profiles_unit.pins.delete("a1")
                with self.assertRaises(AuthPinNotFoundError):
                    await profiles_unit.pins.get("a1")
                raise ZeroDivisionError
        self.assertEqual(await self.read(), before)

    async def test_a_profile_of_a_pin_alone_has_no_password(self) -> None:
        # both lie in one document
        profiles_unit = self.project.auth.storage.profiles
        await profiles_unit.pins.put("a1", "pin")
        with self.assertRaises(AuthSecretNotFoundError):
            await profiles_unit.secrets.get("a1")

    async def test_a_session_closed_by_a_version_before_is_not_open(self) -> None:
        # kept among the open ones then, its token must open nothing now
        sessions_unit = self.project.auth.storage.sessions
        session = create_session("s1", "h1")
        await sessions_unit.open(session)
        client = await self.server.mongodb.clients.default
        await client.client["ingot_auth"]["auth_sessions"].update_one(
            {"_id": "s1"}, {"$set": {"closed_at": NOW, "close_reason": "revoked"}}
        )
        self.assertEqual(await sessions_unit.get_open("a1"), ())
        self.assertEqual(await sessions_unit.get_all_open(None, 10), ())
        for call in (
            sessions_unit.find("h1"),
            sessions_unit.touch("s1", NOW),
            sessions_unit.close(session, AuthSessionCloseReason.REVOKED, NOW),
        ):
            with self.assertRaises(AuthSessionNotFoundError):
                await call

    async def test_the_server_refuses_what_is_kept_once(self) -> None:
        """Two processes may both see it free: the index has the last word."""
        storage_unit = self.project.auth.storage
        async with storage_unit.transaction(owner=None):
            pass  # the collections made
        client = await self.server.mongodb.clients.default
        database = client.client["ingot_auth"]
        unique = {
            (name, tuple(key for key, _ in index["key"]))
            for name in await database.list_collection_names()
            for index in (await database[name].index_information()).values()
            if index.get("unique")
        }
        self.assertEqual(
            unique,
            {
                ("auth_access_members", ("group", "profile_uid")),
                ("auth_profiles_identities", ("kind", "value")),
                ("auth_sessions", ("token_hash",)),
                ("auth_slices", ("archive", "since")),
            },
        )


class MongoDbProfilesStorageTestCase(
    ServerMixin, AuthProfilesStorageContract, ProjectTestCase
):
    pass


class MongoDbIdentitiesStorageTestCase(
    ServerMixin, AuthIdentitiesStorageContract, ProjectTestCase
):
    pass


class MongoDbActivitiesStorageTestCase(
    ServerMixin, AuthActivitiesStorageContract, ProjectTestCase
):
    async def test_a_slice_is_a_collection_of_its_archive(self) -> None:
        storage_unit = self.project.auth.storage
        then = NOW - datetime.timedelta(days=60)
        await storage_unit.activities.append(then, create_record(when=then))
        await storage_unit.sessions.closed.prepare(NOW)
        # the archives share a registry, each listing its own alone
        (october,) = [
            kept
            for kept in await storage_unit.activities.get_slices()
            if kept.since <= then < kept.until
        ]
        self.assertNotIn(
            october.uid,
            [kept.uid for kept in await storage_unit.sessions.closed.get_slices()],
        )
        client = await self.server.mongodb.clients.default
        database = client.client["ingot_auth"]
        self.assertIn(october.location, await database.list_collection_names())
        # deleted, its records are gone from the disk, not from the list alone
        await storage_unit.activities.delete(october.uid, NOW)
        self.assertNotIn(october.location, await database.list_collection_names())


class MongoDbPinsStorageTestCase(ServerMixin, AuthPinsStorageContract, ProjectTestCase):
    pass


class MongoDbSecretsStorageTestCase(
    ServerMixin, AuthSecretsStorageContract, ProjectTestCase
):
    pass


class MongoDbSignUpRecordsStorageTestCase(
    ServerMixin, AuthSignUpRecordsStorageContract, ProjectTestCase
):
    pass


class MongoDbMembersStorageTestCase(
    ServerMixin, AuthMembersStorageContract, ProjectTestCase
):
    pass


class MongoDbSessionsStorageTestCase(
    ServerMixin, AuthSessionsStorageContract, ProjectTestCase
):
    pass
