import contextlib
import datetime
import dataclasses
import io
import os
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import Caller, OperationPermissionsError
from ingots.puer import Slot
from ingots.defaults.cli import CommandRunner

from ingot_auth.__main__ import (
    AuthMonthlyMemoryStorage,
    AuthMemoryProject,
    AuthMemorySessionsUnit,
)
from ingot_auth.activities import (
    AuthActivitiesUnit,
    AuthActivityContext,
    AuthListActivitiesParameters,
    AuthSwallowActivityFailure,
)
from ingot_auth.auth import AuthUnit
from ingot_auth.caches import AuthCaller
from ingot_auth.contrib.caches.memory import AuthMemoryCache
from ingot_auth.contrib.storages.memory import (
    AuthMemoryActivitiesStorage,
)
from ingot_auth.project import AuthProject
from ingot_auth.registry.operations import (
    AuthProvedDeleteItemParameters,
    AuthRenameItemParameters,
)
from ingot_auth.slices import AuthDeleteSliceParameters, AuthListSlicesParameters
from ingot_auth.storages import (
    AuthActivityQuery,
    AuthSliceNotDeletableError,
    BaseAuthArchiveStorage,
    AuthDailySlicing,
    AuthMonthlySlicing,
    AuthWeeklySlicing,
    AuthYearlySlicing,
    AuthActivityAction,
    AuthAttr,
    AuthAttrType,
    AuthSessionAttr,
    AuthSessionAttrSource,
    AuthSlice,
    AuthTag,
)
from ingot_auth.testing.contracts import create_record
from tests import QUIET, ROOT, find_activities, masks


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
    values: dict[str, list[int]]


class ActivitiesTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.project: AuthProject = AuthMemoryProject()

    async def run_operation(
        self, factory: t.Any, parameters: t.Any, caller: Caller = ROOT
    ) -> t.Any:
        operations = self.project.operations
        metadata = operations.create_metadata(caller, run_uid="r1")
        return await operations.runner.run(factory, parameters, metadata)

    async def find(self, **filters: t.Any) -> t.Any:
        query = AuthListActivitiesParameters(**filters)
        return await find_activities(self.project, query)

    async def test_a_registry_records_its_changes(self) -> None:
        auth = self.project.auth
        tags = auth.profiles.tags
        caller = AuthCaller(
            uid="op",
            session_uid="s9",
            permissions=masks(*tags.permissions.flags),
            profile_hash="h",
        )
        await self.run_operation(tags.op_create, AuthTag(uid=1, name="beta"), caller)
        await self.run_operation(
            tags.op_rename, AuthRenameItemParameters(uid=1, name="staff"), caller
        )
        await self.run_operation(
            tags.op_delete, AuthProvedDeleteItemParameters(uid=1), caller
        )
        records = await self.find()
        self.assertEqual(
            [(r.action, r.entity_type, r.entity_uid, r.context) for r in records],
            [
                (AuthActivityAction.DELETE, "auth.profiles.tags", "1", {}),
                (
                    AuthActivityAction.UPDATE,
                    "auth.profiles.tags",
                    "1",
                    {"name": "staff"},
                ),
                (AuthActivityAction.CREATE, "auth.profiles.tags", "1", {}),
            ],
        )
        self.assertEqual(
            {(r.who, r.session_uid, r.run_uid) for r in records}, {("op", "s9", "r1")}
        )

    async def test_an_attribute_created_tells_what_it_is(self) -> None:
        auth = self.project.auth
        await self.run_operation(
            auth.profiles.attrs.op_create,
            AuthAttr(uid=1, name="first_name", type=AuthAttrType.STR),
        )
        await self.run_operation(
            auth.sessions.attrs.op_create,
            AuthSessionAttr(
                uid=1,
                name="ip",
                type=AuthAttrType.STR,
                source=AuthSessionAttrSource.TRANSPORT,
            ),
        )
        session_attr, profile_attr = await self.find()
        self.assertEqual(
            (profile_attr.entity_type, profile_attr.context),
            ("auth.profiles.attrs", {"name": "first_name", "type": "str"}),
        )
        self.assertEqual(
            (session_attr.who, session_attr.session_uid, session_attr.context),
            ("root", None, {"name": "ip", "type": "str", "source": "transport"}),
        )

    async def test_a_context_is_kept_as_plain_values(self) -> None:
        auth = self.project.auth
        metadata = self.project.operations.create_metadata(ROOT, run_uid="r1")
        context = ManyKindsSet(
            tag_uids=frozenset({3, 1}), attr_uids=(2, 1), values={"a": [1]}
        )
        await auth.activities.record(
            auth.profiles, "a1", AuthActivityAction.UPDATE, metadata, context=context
        )
        (record,) = await self.find()
        self.assertEqual(
            record.context,
            {"tag_uids": [1, 3], "attr_uids": [2, 1], "values": {"a": [1]}},
        )

    async def test_a_strict_log_fails_the_change_with_it(self) -> None:
        tags = self.project.auth.profiles.tags
        with mock.patch.object(
            AuthMemoryActivitiesStorage, "_append", side_effect=OSError("gone")
        ):
            with self.assertRaises(OSError):
                await self.run_operation(tags.op_create, AuthTag(uid=1, name="beta"))
        self.assertEqual(await self.project.auth.storage.profiles.tags.get_all(), ())

    async def test_a_swallowed_failure_lets_the_change_through(self) -> None:
        self.project = SwallowProject()
        tags = self.project.auth.profiles.tags
        with (
            mock.patch.object(
                AuthMemoryActivitiesStorage, "_append", side_effect=OSError("gone")
            ),
            self.assertLogs("ingot_auth.activities.failures", "ERROR") as logs,
        ):
            await self.run_operation(tags.op_create, AuthTag(uid=1, name="beta"))
        self.assertEqual(
            len(await self.project.auth.storage.profiles.tags.get_all()), 1
        )
        self.assertEqual(await self.find(), ())
        self.assertIn("is not recorded", logs.output[0])

    async def test_the_auditors_read_the_log_the_others_not(self) -> None:
        auth = self.project.auth
        await self.run_operation(
            auth.profiles.tags.op_create, AuthTag(uid=1, name="beta")
        )
        auditor = Caller(
            uid="au", permissions=auth.activities.grp_auditors.get_permissions()
        )
        query = AuthListActivitiesParameters(entity_type="auth.profiles.tags")
        records = await self.run_operation(auth.activities.op_list, query, auditor)
        self.assertEqual([r.entity_uid for r in records], ["1"])
        with self.assertRaises(OperationPermissionsError):
            await self.run_operation(auth.activities.op_list, query, Caller(uid="a1"))

    async def test_an_empty_log_has_no_slice_and_no_record(self) -> None:
        auth = self.project.auth
        lists = AuthListSlicesParameters()
        self.assertEqual(
            await self.run_operation(auth.activities.slices.op_list, lists), ()
        )
        records = await self.run_operation(
            auth.activities.op_list, AuthListActivitiesParameters()
        )
        self.assertEqual(records, ())

    async def test_the_auditors_list_the_slices_the_current_one_begun(self) -> None:
        auth = self.project.auth
        slices = auth.activities.slices
        await auth.storage.activities.prepare(_at(2026, 11, 30, 12))  # and ahead
        auditor = Caller(
            uid="au", permissions=auth.activities.grp_auditors.get_permissions()
        )
        listed = await self.run_operation(
            slices.op_list, AuthListSlicesParameters(), auditor
        )
        self.assertEqual(
            [(kept.uid, kept.count) for kept in listed],
            [("202612010000", 0), ("202611010000", 0)],
        )
        with mock.patch.object(slices, "_get_now", return_value=_at(2026, 11, 30, 13)):
            current = await slices.get_current()
        self.assertEqual(current and current.uid, "202611010000")
        with self.assertRaises(OperationPermissionsError):
            await self.run_operation(
                slices.op_list, AuthListSlicesParameters(), Caller(uid="a1")
            )


class DeleteSliceTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.project: AuthProject = AuthMemoryProject()
        archive = self.project.auth.storage.activities
        for when in (_at(2026, 10, 5), _at(2026, 11, 5)):
            await archive.append(when, create_record(when=when))

    async def run_operation(
        self, factory: t.Any, parameters: t.Any, caller: Caller = ROOT
    ) -> t.Any:
        operations = self.project.operations
        metadata = operations.create_metadata(caller, run_uid="r1")
        return await operations.runner.run(factory, parameters, metadata)

    async def test_root_deletes_the_oldest_slice_recorded(self) -> None:
        slices = self.project.auth.activities.slices
        october = AuthDeleteSliceParameters(slice_uid="202610010000")
        deleted = await self.run_operation(slices.op_delete, october)
        self.assertEqual((deleted.uid, deleted.count), ("202610010000", 1))
        listed = await self.run_operation(slices.op_list, AuthListSlicesParameters())
        self.assertNotIn("202610010000", [kept.uid for kept in listed])
        (record,) = await find_activities(
            self.project, AuthActivityQuery(entity_type="auth.activities.slices")
        )
        self.assertEqual(
            (record.who, record.action, record.entity_uid, record.context),
            (
                "root",
                AuthActivityAction.DELETE,
                "202610010000",
                {"since": _at(2026, 10, 1), "until": _at(2026, 11, 1), "count": 1},
            ),
        )

    async def test_no_group_of_the_core_deletes_a_slice(self) -> None:
        auth = self.project.auth
        october = AuthDeleteSliceParameters(slice_uid="202610010000")
        for group in (auth.activities.grp_auditors, auth.sessions.grp_admins):
            caller = Caller(uid="op", permissions=group.get_permissions())
            with self.subTest(group=group.get_name()):
                with self.assertRaises(OperationPermissionsError):
                    await self.run_operation(
                        auth.activities.slices.op_delete, october, caller
                    )

    async def test_a_slice_not_the_oldest_is_kept(self) -> None:
        slices = self.project.auth.activities.slices
        november = AuthDeleteSliceParameters(slice_uid="202611010000")
        with self.assertRaises(AuthSliceNotDeletableError):
            await self.run_operation(slices.op_delete, november)


class SlicingsTestCase(unittest.TestCase):
    def test_each_slicing_tells_the_period_of_a_moment(self) -> None:
        for slicing, when, period in (
            (AuthDailySlicing(), _at(2026, 12, 31, 23), ((2026, 12, 31), (2027, 1, 1))),
            # an ISO week of two years, Monday to Monday
            (AuthWeeklySlicing(), _at(2027, 1, 1, 9), ((2026, 12, 28), (2027, 1, 4))),
            (AuthMonthlySlicing(), _at(2026, 12, 15), ((2026, 12, 1), (2027, 1, 1))),
            (AuthYearlySlicing(), _at(2026, 7, 4), ((2026, 1, 1), (2027, 1, 1))),
        ):
            with self.subTest(slicing=type(slicing).__name__):
                since, until = slicing.get_period(when)
                self.assertEqual((since, until), (_at(*period[0]), _at(*period[1])))

    def test_a_moment_of_another_offset_is_taken_in_utc(self) -> None:
        minsk = datetime.timezone(datetime.timedelta(hours=3))
        when = datetime.datetime(2026, 12, 1, 1, tzinfo=minsk)  # 30th in UTC
        since, _ = AuthMonthlySlicing().get_period(when)
        self.assertEqual(since, _at(2026, 11, 1))


def _at(year: int, month: int, day: int, hour: int = 0) -> datetime.datetime:
    return datetime.datetime(year, month, day, hour, tzinfo=datetime.UTC)


class CommandsTestCase(unittest.TestCase):
    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))

    def run_project(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = CommandRunner(AuthMemoryProject, [*QUIET, *argv]).run()
            except SystemExit as error:  # argparse refuses what it cannot read
                code = int(error.code or 0)
        return code, out.getvalue()

    def test_the_activities_are_printed(self) -> None:
        kept = AuthSlice(
            uid="202611010000",
            since=datetime.datetime(2026, 11, 1, tzinfo=datetime.UTC),
            until=datetime.datetime(2026, 12, 1, tzinfo=datetime.UTC),
            count=2,
            location="202611010000",
        )
        with (
            mock.patch.object(
                AuthMemoryActivitiesStorage, "_find", autospec=True
            ) as find,
            mock.patch.object(
                AuthMemoryActivitiesStorage,
                "_get_slices",
                autospec=True,
                return_value=(kept,),
            ),
        ):
            find.return_value = (
                create_record(session_uid="s1", context={"ids": [1, 3]}),
                create_record(),
            )
            code, out = self.run_project(
                "auth",
                "activities",
                "list",
                "--entity",
                "auth.profiles:a1",
                "--who",
                "root",
                "--session",
                "s1",
                "--action",
                "update",
                "--since",
                "2026-11-15T00:00:00+00:00",
                "--until",
                "2026-11-16T00:00:00+00:00",
                "--limit",
                "5",
                "--slice",
                "202611010000",
            )
        when = "2026-11-02T09:30:15.123000+00:00"
        self.assertEqual(
            (code, out),
            (
                0,
                f"{when}\troot\ts1\tcreate\tauth.profiles.tags\t1\tr1\tids=[1, 3]\n"
                f"{when}\troot\t-\tcreate\tauth.profiles.tags\t1\tr1\n",
            ),
        )
        query = find.call_args.args[2]
        self.assertEqual(
            (query.entity_type, query.entity_uid, query.who, query.session_uid),
            ("auth.profiles", "a1", "root", "s1"),
        )
        self.assertEqual((query.action, query.limit), (AuthActivityAction.UPDATE, 5))

    def test_the_slices_are_printed(self) -> None:
        kept = AuthSlice(
            uid="202611010000",
            since=_at(2026, 11, 1),
            until=_at(2026, 12, 1),
            count=0,
            location="auth_activities_202611010000",
        )
        with (
            mock.patch.object(
                AuthMemoryActivitiesStorage, "_get_slices", return_value=(kept,)
            ),
            mock.patch.object(AuthMemoryActivitiesStorage, "_count", return_value=7),
        ):
            code, out = self.run_project("auth", "activities", "slices", "list")
        self.assertEqual(
            (code, out),
            (
                0,
                "202611010000\t2026-11-01T00:00:00+00:00\t2026-12-01T00:00:00+00:00"
                "\t7\tauth_activities_202611010000\n",
            ),
        )

    def test_a_slice_deleted_is_printed(self) -> None:
        kept = AuthSlice(
            uid="202611010000",
            since=_at(2026, 11, 1),
            until=_at(2026, 12, 1),
            count=3,
            location="202611010000",
        )
        with mock.patch.object(
            BaseAuthArchiveStorage, "delete", autospec=True, return_value=kept
        ) as delete:
            code, out = self.run_project(
                "auth", "activities", "slices", "delete", "202611010000"
            )
        self.assertEqual(
            (code, out),
            (
                0,
                "202611010000\t2026-11-01T00:00:00+00:00\t2026-12-01T00:00:00+00:00"
                "\t3\t202611010000\n",
            ),
        )
        self.assertEqual(delete.call_args.args[1], "202611010000")

    def test_a_time_with_no_offset_is_refused(self) -> None:
        code, _ = self.run_project(
            "auth", "activities", "list", "--since", "2026-11-15T00:00:00"
        )
        self.assertEqual(code, 2)
