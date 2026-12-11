"""The contracts of the addon, on the storage in memory."""

import unittest

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.project import AuthProject
from ingot_auth.testing.contracts import (
    AuthActivitiesStorageContract,
    AuthAttemptsCacheContract,
    AuthCallersCacheContract,
    AuthIdentitiesStorageContract,
    AuthMembersStorageContract,
    AuthPinsStorageContract,
    AuthProfilesStorageContract,
    AuthSecretsStorageContract,
    AuthSessionsCacheContract,
    AuthSessionsStorageContract,
    AuthSignUpRecordsStorageContract,
    AuthStorageTransactionsContract,
)


class MemoryStorageMixin:
    async def create_project(self) -> AuthProject:
        return AuthMemoryProject()


class MemoryProfilesStorageTestCase(
    MemoryStorageMixin,
    AuthProfilesStorageContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass


class MemoryIdentitiesStorageTestCase(
    MemoryStorageMixin,
    AuthIdentitiesStorageContract,
    AuthMembersStorageContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass


class MemoryActivitiesStorageTestCase(
    MemoryStorageMixin,
    AuthActivitiesStorageContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass


class MemoryPinsStorageTestCase(
    MemoryStorageMixin,
    AuthPinsStorageContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass


class MemorySecretsStorageTestCase(
    MemoryStorageMixin,
    AuthSecretsStorageContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass


class MemorySignUpRecordsStorageTestCase(
    MemoryStorageMixin,
    AuthSignUpRecordsStorageContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass


class MemoryMembersStorageTestCase(
    MemoryStorageMixin,
    AuthMembersStorageContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass


class MemoryAttemptsCacheTestCase(
    MemoryStorageMixin, AuthAttemptsCacheContract, unittest.IsolatedAsyncioTestCase
):
    pass


class MemoryStorageTransactionsTestCase(
    MemoryStorageMixin,
    AuthStorageTransactionsContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass


class MemorySessionsStorageTestCase(
    MemoryStorageMixin,
    AuthSessionsStorageContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass


class MemorySessionsCacheTestCase(
    MemoryStorageMixin,
    AuthSessionsCacheContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass


class MemoryCallersCacheTestCase(
    MemoryStorageMixin,
    AuthCallersCacheContract,
    unittest.IsolatedAsyncioTestCase,
):
    pass
