"""The sessions: their tokens, lifetime and limit, their user and their operator."""

import datetime
import typing as t
import unittest
from unittest import mock

from ingot_auth.contrib.caches.memory import (
    AuthMemoryCallersCache,
    AuthMemorySessionsCache,
)
from ingot_auth.sessions import AuthSessionsUnit
from ingot_auth.storages import AuthStorage

NOW: t.Final = datetime.datetime(2026, 11, 12, 12, tzinfo=datetime.UTC)
SECOND: t.Final = datetime.timedelta(seconds=1)
MINUTE: t.Final = datetime.timedelta(minutes=1)
DAY: t.Final = datetime.timedelta(days=1)


class ClockFixture(unittest.TestCase):
    """The sessions, their caches and their storage at :attr:`now`, ``NOW`` first."""

    now: datetime.datetime

    @t.override
    def setUp(self) -> None:
        super().setUp()
        self.now = NOW
        for owner in (
            AuthSessionsUnit,
            AuthMemorySessionsCache,
            AuthMemoryCallersCache,
            AuthStorage,
        ):
            self.enterContext(
                mock.patch.object(owner, "_get_now", side_effect=lambda: self.now)
            )
