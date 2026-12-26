"""The replies of the sign-in held to a floor, a refusal as a success."""

import asyncio
import typing as t
import unittest
from unittest import mock

from ingots.puer import Slot

from ingot_auth.__main__ import (
    AuthMemoryProject,
    AuthMemorySessionsUnit,
    AuthMonthlyMemoryStorage,
)
from ingot_auth.auth import AuthUnit
from ingot_auth.contrib.caches.memory import AuthMemoryCache
from ingot_auth.methods import AuthMethodRefusedError
from ingot_auth.project import AuthProject
from ingot_auth.sign_in import (
    AuthFloorTiming,
    AuthNoTiming,
    AuthSignInUnit,
    BaseAuthTiming,
)
from ingot_auth.testing.methods import AuthTestingStart

from tests.sign_in.test_sign_in import SignInMixin, TstMethodsUnit


class FloorSignInUnit(AuthSignInUnit):
    timing = Slot(AuthFloorTiming)


# the timing of the unit in memory is none, which no floor extends
class FloorAuthUnit(AuthUnit):
    storage = Slot(AuthMonthlyMemoryStorage)
    cache = Slot(AuthMemoryCache)
    sessions = Slot(AuthMemorySessionsUnit)
    methods = Slot(TstMethodsUnit)
    sign_in = Slot(FloorSignInUnit)


class FloorProject(AuthProject):
    auth = Slot(FloorAuthUnit)


class TimingTestCase(SignInMixin, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.project = FloorProject()
        self.project.settings.configs.apply({"AUTH_SIGN_IN_MIN_DURATION": 0.5})
        self.time = 100.0
        path = "ingot_auth.sign_in.timings"
        clock = self.enterContext(mock.patch(f"{path}.time"))
        clock.monotonic.side_effect = lambda: self.time
        self.sleep = self.enterContext(
            mock.patch(f"{path}.asyncio.sleep", new_callable=mock.AsyncMock)
        )

    def get_slept(self) -> list[float]:
        """How long each reply so far was held, forgotten then."""
        slept = [round(call.args[0], 3) for call in self.sleep.await_args_list]
        self.sleep.reset_mock()
        return slept

    async def test_every_reply_and_refusal_waits_for_the_floor(self) -> None:
        await self.start_sign_up(AuthTestingStart(subject="a@b.c"))
        self.assertEqual(self.get_slept(), [])
        await self.start(AuthTestingStart(subject="a@b.c"))
        self.assertEqual(self.get_slept(), [0.5])
        with self.assertRaises(AuthMethodRefusedError):
            await self.start(AuthTestingStart(subject="unbound"))
        self.assertEqual(self.get_slept(), [0.5])
        attempt_uid = await self.challenge("a@b.c", code="1")
        with self.assertRaises(AuthMethodRefusedError):
            await self.answer(attempt_uid, "2")
        await self.answer(attempt_uid, "1")
        self.assertEqual(self.get_slept(), [0.5, 0.5, 0.5])

    async def test_a_reply_is_held_for_the_rest_of_the_floor_alone(self) -> None:
        for spent, held in ((0.2, [0.3]), (0.6, [])):
            with self.subTest(spent=spent):
                async with self.project.auth.sign_in.timing.hold():
                    self.time += spent
                self.assertEqual(self.get_slept(), held)

    async def test_a_task_cancelled_is_not_held(self) -> None:
        with self.assertRaises(asyncio.CancelledError):
            async with self.project.auth.sign_in.timing.hold():
                raise asyncio.CancelledError
        self.assertEqual(self.get_slept(), [])

    async def test_no_timing_holds_nothing(self) -> None:
        project = AuthMemoryProject()
        timing = project.auth.sign_in.timing
        self.assertIsInstance(timing, AuthNoTiming)
        async with timing.hold():
            pass
        self.assertEqual(self.get_slept(), [])

    def test_the_sign_in_has_no_timing_by_default(self) -> None:
        self.assertIs(AuthSignInUnit.timing.cls, BaseAuthTiming)
