"""The cache in memory, by the contracts of the addon."""

import datetime
import unittest

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.contrib.caches.memory.marks import AuthMemoryMarks
from ingot_auth.project import AuthProject
from ingot_auth.testing.contracts import (
    AuthAttemptsCacheContract,
    AuthCallersCacheContract,
    AuthSessionsCacheContract,
)


class MemoryCacheMixin:
    async def create_project(self) -> AuthProject:
        return AuthMemoryProject()


class MemoryMarksTestCase(unittest.TestCase):
    def test_the_marks_whose_time_is_over_do_not_pile_up(self) -> None:
        marks = AuthMemoryMarks()
        now = datetime.datetime(2026, 12, 26, tzinfo=datetime.UTC)
        second = datetime.timedelta(seconds=1)
        for key in ("a", "b", "a"):  # marked again, it is of the last
            marks.add(key, now + second, now)
            now += second / 2
        marks.add("c", now + second, now)
        self.assertEqual(list(marks._marks), ["a", "c"])
        self.assertTrue(marks.has("a", now))
        self.assertFalse(marks.has("b", now))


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
