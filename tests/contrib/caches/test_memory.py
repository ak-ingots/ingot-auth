"""The cache in memory, by the contracts of the addon."""

import unittest

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.project import AuthProject
from ingot_auth.testing.contracts import (
    AuthAttemptsCacheContract,
    AuthCallersCacheContract,
    AuthSessionsCacheContract,
)


class MemoryCacheMixin:
    async def create_project(self) -> AuthProject:
        return AuthMemoryProject()


class MemoryAttemptsCacheTestCase(
    MemoryCacheMixin, AuthAttemptsCacheContract, unittest.IsolatedAsyncioTestCase
):
    pass


class MemorySessionsCacheTestCase(
    MemoryCacheMixin, AuthSessionsCacheContract, unittest.IsolatedAsyncioTestCase
):
    pass


class MemoryCallersCacheTestCase(
    MemoryCacheMixin, AuthCallersCacheContract, unittest.IsolatedAsyncioTestCase
):
    pass
