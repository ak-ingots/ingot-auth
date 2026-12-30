import datetime
import os
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import Caller, OperationPermissionsError

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.activities import AuthActivitySlicesUnit
from ingot_auth.contrib.storages.memory import AuthMemoryActivitiesStorage
from ingot_auth.slices import AuthDeleteSliceParameters, AuthListSlicesParameters
from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthDailySlicing,
    AuthMonthlySlicing,
    AuthSlice,
    AuthSliceNotDeletableError,
    AuthWeeklySlicing,
    AuthYearlySlicing,
)
from ingot_auth.testing.contracts import create_record

from tests import CommandsMixin, OperationsMixin, find_activities
from tests.activities import at


class SlicesTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    """A log of October and November, read in November."""

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.now = self.enterContext(
            mock.patch.object(
                AuthActivitySlicesUnit, "_get_now", return_value=at(2026, 11, 30, 13)
            )
        )
        self.project = AuthMemoryProject()
        self.slices = self.project.auth.activities.slices
        self.archive = self.project.auth.storage.activities
        for when in (at(2026, 10, 5), at(2026, 11, 5)):
            await self.archive.append(when, create_record(when=when))

    async def list(self) -> list[tuple[str, int | None]]:
        parameters = AuthListSlicesParameters()
        listed = await self.run_operation(self.slices.op_list, parameters)
        return [(kept.uid, kept.count) for kept in listed]

    async def test_the_current_slice_is_the_newest_that_began(self) -> None:
        await self.archive.prepare(at(2026, 11, 30, 12))  # that of December too
        self.assertEqual(
            await self.list(),
            [("202612010000", 0), ("202611010000", 1), ("202610010000", 1)],
        )
        for now, uid in (
            (at(2026, 11, 30, 13), "202611010000"),
            (at(2026, 12, 1), "202612010000"),
        ):
            with self.subTest(now=now):
                self.now.return_value = now
                current = await self.slices.get_current()
                self.assertEqual(current and current.uid, uid)

    async def test_the_oldest_slice_is_deleted_and_recorded(self) -> None:
        october = AuthDeleteSliceParameters(slice_uid="202610010000")
        deleted = await self.run_operation(self.slices.op_delete, october)
        self.assertEqual((deleted.uid, deleted.count), ("202610010000", 1))
        self.assertNotIn("202610010000", [uid for uid, _ in await self.list()])
        (record,) = await find_activities(
            self.project, AuthActivityQuery(entity_type="auth.activities.slices")
        )
        self.assertEqual(
            (record.who, record.action, record.entity_uid, record.context),
            (
                "root",
                AuthActivityAction.DELETE,
                "202610010000",
                {"since": at(2026, 10, 1), "until": at(2026, 11, 1), "count": 1},
            ),
        )

    async def test_a_slice_not_the_oldest_or_not_ended_is_kept(self) -> None:
        november = AuthDeleteSliceParameters(slice_uid="202611010000")
        with self.assertRaises(AuthSliceNotDeletableError):
            await self.run_operation(self.slices.op_delete, november)
        october = AuthDeleteSliceParameters(slice_uid="202610010000")
        self.now.return_value = at(2026, 10, 31, 23)
        with self.assertRaises(AuthSliceNotDeletableError):
            await self.run_operation(self.slices.op_delete, october)
        self.assertEqual(await self.list(), [("202611010000", 1), ("202610010000", 1)])

    async def test_no_group_of_the_core_deletes_a_slice(self) -> None:
        # an auditor never erases the trace it reads
        october = AuthDeleteSliceParameters(slice_uid="202610010000")
        groups_unit = self.project.auth.access.groups
        for name in groups_unit.get_names():
            caller = Caller(
                uid="op", permissions=groups_unit.get(name).get_permissions()
            )
            with self.subTest(group=name):
                with self.assertRaises(OperationPermissionsError):
                    await self.run_operation(self.slices.op_delete, october, caller)


class SlicingsTestCase(unittest.TestCase):
    def test_each_slicing_tells_the_period_of_a_moment(self) -> None:
        for slicing, when, period in (
            (AuthDailySlicing(), at(2026, 12, 31, 23), ((2026, 12, 31), (2027, 1, 1))),
            # an ISO week of two years, Monday to Monday
            (AuthWeeklySlicing(), at(2027, 1, 1, 9), ((2026, 12, 28), (2027, 1, 4))),
            (AuthMonthlySlicing(), at(2026, 12, 15), ((2026, 12, 1), (2027, 1, 1))),
            (AuthYearlySlicing(), at(2026, 7, 4), ((2026, 1, 1), (2027, 1, 1))),
        ):
            with self.subTest(slicing=type(slicing).__name__):
                since, until = slicing.get_period(when)
                self.assertEqual((since, until), (at(*period[0]), at(*period[1])))

    def test_a_moment_of_another_offset_is_taken_in_utc(self) -> None:
        minsk = datetime.timezone(datetime.timedelta(hours=3))
        when = datetime.datetime(2026, 12, 1, 1, tzinfo=minsk)  # 30th in UTC
        since, _ = AuthMonthlySlicing().get_period(when)
        self.assertEqual(since, at(2026, 11, 1))


class SlicesCommandsTestCase(CommandsMixin, unittest.TestCase):
    PROJECT = AuthMemoryProject

    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))
        self.kept = AuthSlice(
            uid="202611010000",
            since=at(2026, 11, 1),
            until=at(2026, 12, 1),
            count=7,
            location="auth_activities_202611010000",
        )
        self.printed = (
            "202611010000\t2026-11-01T00:00:00+00:00\t2026-12-01T00:00:00+00:00"
            "\t7\tauth_activities_202611010000\n"
        )

    def test_the_slices_are_printed(self) -> None:
        with (
            mock.patch.object(
                AuthMemoryActivitiesStorage, "_get_slices", return_value=(self.kept,)
            ),
            mock.patch.object(AuthMemoryActivitiesStorage, "_count", return_value=7),
        ):
            printed = self.run_project("auth", "activities", "slices", "list")
        self.assertEqual(printed, (0, self.printed))

    def test_a_slice_deleted_is_printed(self) -> None:
        with mock.patch.object(
            AuthMemoryActivitiesStorage, "delete", return_value=self.kept
        ) as delete:
            printed = self.run_project(
                "auth", "activities", "slices", "delete", "202611010000"
            )
        self.assertEqual(printed, (0, self.printed))
        self.assertEqual(delete.call_args.args[0], "202611010000")
