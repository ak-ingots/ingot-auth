import asyncio
import dataclasses
import datetime
import os
import typing as t
import unittest
from unittest import mock

from ingots.puer import Slot

from ingot_auth.__main__ import (
    AuthMemoryProject,
    AuthMemorySessionsUnit,
    AuthMonthlyMemoryStorage,
)
from ingot_auth.activities import (
    AuthActivitiesUnit,
    AuthActivityContext,
    AuthListActivitiesParameters,
    AuthSwallowActivityFailure,
)
from ingot_auth.auth import AuthUnit
from ingot_auth.callers import AuthCaller
from ingot_auth.contrib.caches.memory import AuthMemoryCache
from ingot_auth.contrib.storages.memory import AuthMemoryActivitiesStorage
from ingot_auth.project import AuthProject
from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthActivityRecord,
    AuthMembership,
    AuthProfile,
    AuthSlice,
)
from ingot_auth.testing.contracts import create_record

from tests import ROOT, CommandsMixin, OperationsMixin, find_activities, masks
from tests.activities import at

MEMBERSHIP: t.Final = AuthMembership(group="auth.sessions.grp_admins", profile_uid="a1")


class SwallowActivitiesUnit(AuthActivitiesUnit):
    failure = Slot(AuthSwallowActivityFailure)


# the log of the auth in memory is strict, which no swallowing extends: an
# auth in memory of its own, swallowing
class SwallowAuthUnit(AuthUnit):
    storage = Slot(AuthMonthlyMemoryStorage)
    cache = Slot(AuthMemoryCache)
    sessions = Slot(AuthMemorySessionsUnit)
    activities = Slot(SwallowActivitiesUnit)


class SwallowProject(AuthProject):
    auth = Slot(SwallowAuthUnit)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ManyKindsSet(AuthActivityContext):
    tag_uids: frozenset[int]
    attr_uids: tuple[int, ...]
    values: dict[int, list[set[int]]]


class RecordTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    """The change recorded: a1 made a member of a group."""

    RUN_UID = "r1"

    async def set_up(self, project: AuthProject) -> None:
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.project = project
        self.members = project.auth.access.members
        await project.auth.storage.profiles.create(
            AuthProfile(uid="a1", created_at=at(2026, 11, 15))
        )

    async def test_a_change_records_who_made_it_when_and_in_which_run(self) -> None:
        await self.set_up(AuthMemoryProject())
        caller = AuthCaller(
            uid="op",
            session_uid="s9",
            permissions=masks(*self.members.permissions.flags),
            profile_hash="h",
        )
        now = at(2026, 11, 15, 9)
        with mock.patch.object(AuthActivitiesUnit, "_get_now", return_value=now):
            await self.run_operation(self.members.op_add, MEMBERSHIP, caller)
            await self.run_operation(self.members.op_remove, MEMBERSHIP, caller)
        added = AuthActivityRecord(
            who="op",
            session_uid="s9",
            action=AuthActivityAction.BIND,
            entity_type="auth.access.members",
            entity_uid="a1",
            context={"group": "auth.sessions.grp_admins"},
            run_uid="r1",
            when=now,
        )
        self.assertEqual(
            await find_activities(self.project),
            (dataclasses.replace(added, action=AuthActivityAction.UNBIND), added),
        )

    async def test_a_context_is_kept_as_plain_values(self) -> None:
        await self.set_up(AuthMemoryProject())
        auth_unit = self.project.auth
        metadata = self.project.operations.create_metadata(caller=ROOT, run_uid="r1")
        context = ManyKindsSet(
            tag_uids=frozenset({3, 1}), attr_uids=(2, 1), values={7: [{3, 1}]}
        )
        await auth_unit.activities.record(
            auth_unit.profiles,
            "a1",
            AuthActivityAction.UPDATE,
            metadata,
            context=context,
        )
        (record,) = await find_activities(self.project)
        self.assertEqual(
            record.context,
            {"tag_uids": [1, 3], "attr_uids": [2, 1], "values": {"7": [[1, 3]]}},
        )

    async def test_a_strict_log_fails_the_change_with_it(self) -> None:
        await self.set_up(AuthMemoryProject())
        members = self.project.auth.storage.access.members
        failing = mock.patch.object(
            AuthMemoryActivitiesStorage, "_append", side_effect=OSError("gone")
        )
        with failing, self.assertRaises(OSError):
            await self.run_operation(self.members.op_add, MEMBERSHIP)
        self.assertEqual(await members.get_groups("a1"), ())
        await members.add(MEMBERSHIP)
        with failing, self.assertRaises(OSError):
            await self.run_operation(self.members.op_remove, MEMBERSHIP)
        self.assertEqual(await members.get_groups("a1"), (MEMBERSHIP.group,))

    async def test_a_swallowed_failure_is_logged_and_the_change_kept(self) -> None:
        await self.set_up(SwallowProject())
        error = OSError("gone")
        with (
            mock.patch.object(
                AuthMemoryActivitiesStorage, "_append", side_effect=error
            ),
            self.assertLogs("ingot_auth.activities.failures", "ERROR") as logs,
        ):
            await self.run_operation(self.members.op_add, MEMBERSHIP)
        members = self.project.auth.storage.access.members
        self.assertEqual(await members.get_groups("a1"), (MEMBERSHIP.group,))
        self.assertEqual(await find_activities(self.project), ())
        # the only trace of the change: who, what and why it is not in the log
        [record] = logs.records
        self.assertRegex(
            record.getMessage(),
            "is not recorded: .*who='root'.*BIND.*entity_uid='a1'.*run_uid='r1'",
        )
        self.assertIs(record.exc_info and record.exc_info[1], error)

    async def test_a_cancellation_is_not_swallowed(self) -> None:
        await self.set_up(SwallowProject())
        with (
            mock.patch.object(
                AuthMemoryActivitiesStorage,
                "_append",
                side_effect=asyncio.CancelledError,
            ),
            self.assertRaises(asyncio.CancelledError),
        ):
            await self.run_operation(self.members.op_add, MEMBERSHIP)
        members = self.project.auth.storage.access.members
        self.assertEqual(await members.get_groups("a1"), ())


class ListActivitiesTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.project = AuthMemoryProject()

    async def list(self, **filters: t.Any) -> list[str]:
        records = await self.run_operation(
            self.project.auth.activities.op_list,
            AuthListActivitiesParameters(**filters),
        )
        return [record.entity_uid for record in records]

    async def test_a_slice_is_read_the_newest_begun_by_default(self) -> None:
        now = datetime.datetime.now(datetime.UTC)
        archive_unit = self.project.auth.storage.activities
        for when, uid in (
            (now - datetime.timedelta(days=62), "old"),
            (now, "now"),
            (now + datetime.timedelta(days=62), "ahead"),
        ):
            await archive_unit.append(when, create_record(when=when, entity_uid=uid))
        self.assertEqual(await self.list(), ["now"])
        self.assertEqual(await self.list(entity_uid="old"), [])
        oldest = (await archive_unit.get_slices())[-1]
        self.assertEqual(await self.list(slice_uid=oldest.uid), ["old"])

    async def test_a_limit_below_one_is_refused(self) -> None:
        for limit in (0, -1):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                await self.list(limit=limit)

    async def test_an_empty_log_has_no_record(self) -> None:
        self.assertEqual(await self.list(), [])


class ActivitiesCommandsTestCase(CommandsMixin, unittest.TestCase):
    PROJECT = AuthMemoryProject

    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))
        kept = AuthSlice(
            uid="202611010000",
            since=at(2026, 11, 1),
            until=at(2026, 12, 1),
            count=2,
            location="",
        )
        self.enterContext(
            mock.patch.object(
                AuthMemoryActivitiesStorage, "_get_slices", return_value=(kept,)
            )
        )
        self.find = self.enterContext(
            mock.patch.object(AuthMemoryActivitiesStorage, "_find", return_value=())
        )

    def test_the_activities_are_printed_a_line_each(self) -> None:
        self.find.return_value = (
            create_record(session_uid="s1", context={"ids": [1, 3]}),
            create_record(),
        )
        when = "2026-11-02T09:30:15.123000+00:00"
        self.assertEqual(
            self.run_project("auth", "activities", "list"),
            (
                0,
                f"{when}\troot\ts1\tcreate\tauth.profiles.tags\t1\tr1\tids=[1, 3]\n"
                f"{when}\troot\t-\tcreate\tauth.profiles.tags\t1\tr1\n",
            ),
        )

    def test_the_options_are_the_query(self) -> None:
        for argv, expected in (
            ((), AuthActivityQuery(limit=100)),
            (
                (
                    *("--entity", "auth.profiles:a1"),
                    *("--who", "root"),
                    *("--session", "s1"),
                    *("--action", "update"),
                    *("--since", "2026-11-15T00:00:00+00:00"),
                    *("--until", "2026-11-16T00:00:00+00:00"),
                    *("--limit", "5"),
                    *("--slice", "202611010000"),
                ),
                AuthActivityQuery(
                    entity_type="auth.profiles",
                    entity_uid="a1",
                    who="root",
                    session_uid="s1",
                    action=AuthActivityAction.UPDATE,
                    since=at(2026, 11, 15),
                    until=at(2026, 11, 16),
                    limit=5,
                ),
            ),
        ):
            with self.subTest(argv=argv):
                code, _ = self.run_project("auth", "activities", "list", *argv)
                self.assertEqual(code, 0)
                kept, query = self.find.call_args.args
                self.assertEqual(kept.uid, "202611010000")
                for field in dataclasses.fields(AuthActivityQuery):
                    name = field.name
                    self.assertEqual(
                        getattr(query, name), getattr(expected, name), name
                    )

    def test_a_slice_unknown_and_an_option_wrong_are_refused(self) -> None:
        with self.assertLogs("ingots.puer.runner", "ERROR"):
            code, _ = self.run_project("auth", "activities", "list", "--slice", "2026")
        self.assertEqual(code, 1)
        for option in ("--since=2026-11-15T00:00:00", "--limit=0", "--limit=-1"):
            with self.subTest(option):
                code, _ = self.run_project("auth", "activities", "list", option)
                self.assertEqual(code, 2)
        self.find.assert_not_called()
