import asyncio
import datetime
import os
import typing as t
import unittest
from unittest import mock

from ingots.puer import Slot

from ingot_auth.__main__ import AuthMemoryUnit, AuthMonthlyMemoryStorage
from ingot_auth.access.groups import AuthGroupNotFoundError
from ingot_auth.contrib.storages.memory import (
    AuthMemoryAccessStorage,
    AuthMemoryMembersStorage,
    AuthMemoryProfilesStorage,
)
from ingot_auth.sessions import AuthSessionsUnit
from ingot_auth.storages import AuthMembership, AuthProfile, AuthProfileNotFoundError

from tests import OWN, CommandsMixin, OperationsMixin
from tests.access import AppProject
from tests.sessions import ClockFixture

NOW: t.Final = datetime.datetime(2026, 11, 9, tzinfo=datetime.UTC)
EDITORS: t.Final = "articles.grp_editors"


class MembersTestCase(OperationsMixin, ClockFixture, unittest.IsolatedAsyncioTestCase):
    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.project = AppProject()
        self.members = self.project.auth.access.members
        for uid in ("a1", "b2"):
            await self.project.auth.storage.profiles.create(
                AuthProfile(uid=uid, created_at=NOW)
            )

    async def add(self, group: str, uid: str) -> None:
        membership = AuthMembership(group=group, profile_uid=uid)
        await self.run_operation(self.members.op_add, membership)

    async def remove(self, group: str, uid: str) -> None:
        membership = AuthMembership(group=group, profile_uid=uid)
        await self.run_operation(self.members.op_remove, membership)

    async def test_the_members_are_added_listed_removed(self) -> None:
        await self.add(EDITORS, "b2")
        await self.add(EDITORS, "a1")
        await self.add("app.grp_admins", "a1")
        await self.remove(EDITORS, "b2")
        uids = await self.run_operation(self.members.op_list, EDITORS)
        self.assertEqual(uids, ("a1",))
        groups = await self.run_operation(self.members.op_list_groups, "a1")
        self.assertEqual(groups, ("app.grp_admins", EDITORS))

    async def test_a_group_unknown_or_keeping_no_members_is_refused(self) -> None:
        for group, message in (
            ("guests", "no group 'guests'"),
            (
                "auth.grp_signed_in",
                "the group 'auth.grp_signed_in' keeps no members",
            ),
            ("auth.grp_system", "the group 'auth.grp_system' keeps no members"),
        ):
            membership = AuthMembership(group=group, profile_uid="a1")
            for factory, parameters in (
                (self.members.op_add, membership),
                (self.members.op_remove, membership),
                (self.members.op_list, group),
            ):
                with self.subTest(group=group, operation=factory):
                    with self.assertRaises(AuthGroupNotFoundError) as error:
                        await self.run_operation(factory, parameters)
                    self.assertEqual(error.exception.name, group)
                    self.assertEqual(str(error.exception), message)

    async def test_a_uid_of_no_profile_is_refused(self) -> None:
        membership = AuthMembership(group=EDITORS, profile_uid="c3")
        for factory, parameters in (
            (self.members.op_add, membership),
            (self.members.op_remove, membership),
            (self.members.op_list_groups, "c3"),
        ):
            with self.subTest(operation=factory):
                with self.assertRaises(AuthProfileNotFoundError):
                    await self.run_operation(factory, parameters)

    async def test_a_user_has_the_union_of_what_its_groups_grant(self) -> None:
        access = self.project.auth.access.permissions
        await self.add(EDITORS, "a1")
        await self.add("shop.grp_buyers", "a1")
        self.assertEqual(
            await access.get_permissions("a1"), OWN | {"shop": 1, "articles": 2}
        )
        # of no group: what every signed-in user has, no more
        self.assertEqual(await access.get_permissions("b2"), OWN)

    async def test_a_group_gone_from_the_code_grants_nothing(self) -> None:
        # listed still, to be found, the groups after it granting theirs
        gone = AuthMembership(group="gone.grp_admins", profile_uid="a1")
        await self.project.auth.storage.access.members.add(gone)
        await self.add("shop.grp_buyers", "a1")
        self.assertEqual(
            await self.project.auth.access.permissions.get_permissions("a1"),
            OWN | {"shop": 1},
        )
        groups = await self.run_operation(self.members.op_list_groups, "a1")
        self.assertEqual(groups, ("gone.grp_admins", "shop.grp_buyers"))

    async def test_a_change_shows_on_the_next_request_of_a_live_session(self) -> None:
        sessions_unit = self.project.auth.sessions
        tokens = [(await sessions_unit.open("a1", "nickname")).token for _ in range(2)]
        for change, permissions in (
            (None, OWN),
            (self.add, OWN | {"articles": 2}),
            (self.remove, OWN),
        ):
            if change is not None:
                await change(EDITORS, "a1")
            for token in tokens:
                caller = await sessions_unit.authenticate(token)
                self.assertEqual(caller.permissions, permissions)
            self.now += AuthSessionsUnit.FORGOTTEN_CALLER_TERM
            for token in tokens:
                cached = await sessions_unit.authenticate(token)
                # so a change has what to forget
                self.assertIs(await sessions_unit.authenticate(token), cached)

    async def test_a_caller_formed_longer_than_the_mark_is_not_cached(self) -> None:
        auth_unit = self.project.auth
        await self.add(EDITORS, "a1")
        token = (await auth_unit.sessions.open("a1", "nickname")).token
        get = auth_unit.access.permissions.get_permissions

        async def get_slowly(uid: str) -> t.Any:
            permissions = await get(uid)
            await self.remove(EDITORS, uid)
            self.now += AuthSessionsUnit.FORGOTTEN_CALLER_TERM
            return permissions

        with mock.patch.object(
            type(auth_unit.access.permissions),
            "get_permissions",
            side_effect=get_slowly,
        ):
            await auth_unit.sessions.authenticate(token)
        caller = await auth_unit.sessions.authenticate(token)
        self.assertEqual(caller.permissions, OWN)

    async def test_a_removal_cancelled_at_its_commit_forgets_the_callers(self) -> None:
        auth_unit = self.project.auth
        await self.add(EDITORS, "a1")
        token = (await auth_unit.sessions.open("a1", "nickname")).token
        self.now += AuthSessionsUnit.FORGOTTEN_CALLER_TERM
        await auth_unit.sessions.authenticate(token)
        commit = type(auth_unit.storage)._commit

        async def commit_cancelled(*args: t.Any) -> None:
            await commit(*args)
            raise asyncio.CancelledError

        with (
            mock.patch.object(type(auth_unit.storage), "_commit", commit_cancelled),
            self.assertRaises(asyncio.CancelledError),
        ):
            await self.remove(EDITORS, "a1")
        caller = await auth_unit.sessions.authenticate(token)
        self.assertEqual(caller.permissions, OWN)

    async def test_a_group_read_before_its_removal_is_not_cached_after(self) -> None:
        auth_unit = self.project.auth
        await self.add(EDITORS, "a1")
        self.now += AuthSessionsUnit.FORGOTTEN_CALLER_TERM
        token = (await auth_unit.sessions.open("a1", "nickname")).token
        put = type(auth_unit.cache.callers)._put

        async def put_late(*args: t.Any) -> None:
            await self.remove(EDITORS, "a1")
            await put(*args)

        with mock.patch.object(type(auth_unit.cache.callers), "_put", put_late):
            await auth_unit.sessions.authenticate(token)
        caller = await auth_unit.sessions.authenticate(token)
        self.assertEqual(caller.permissions, OWN)


class KeptMembersStorage(AuthMemoryMembersStorage):
    """The memberships outliving a project, as a command is one of its own."""

    KEPT: t.ClassVar[set[tuple[str, str]]] = set()

    def __init__(self) -> None:
        super().__init__()
        self._memberships = self.KEPT


class KeptProfilesStorage(AuthMemoryProfilesStorage):
    def __init__(self) -> None:
        super().__init__()
        self._profiles["a1"] = AuthProfile(uid="a1", created_at=NOW)


class KeptAccessStorage(AuthMemoryAccessStorage):
    members = Slot(KeptMembersStorage)


class KeptStorage(AuthMonthlyMemoryStorage):
    profiles = Slot(KeptProfilesStorage)
    access = Slot(KeptAccessStorage)


class KeptAuthUnit(AuthMemoryUnit):
    storage = Slot(KeptStorage)


class KeptProject(AppProject):
    auth = Slot(KeptAuthUnit)


class MembersCommandsTestCase(CommandsMixin, unittest.TestCase):
    PROJECT = KeptProject

    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))
        KeptMembersStorage.KEPT.clear()

    def test_the_operator_adds_lists_and_removes_a_member(self) -> None:
        for argv, printed in (
            (("add", "app.grp_admins", "a1"), ""),
            (("list", "app.grp_admins"), "a1\n"),
            (("list-groups", "a1"), "app.grp_admins\n"),
            (("remove", "app.grp_admins", "a1"), ""),
            (("list", "app.grp_admins"), ""),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(
                    self.run_project("auth", "access", "members", *argv), (0, printed)
                )

    def test_an_unknown_group_fails_the_command_by_its_message(self) -> None:
        with self.assertLogs("ingots.puer.runner", "ERROR") as logs:
            code, _ = self.run_project(
                "auth", "access", "members", "add", "guests", "a1"
            )
        self.assertEqual(code, 1)
        # a mistake of the operator, a UserError: told with no traceback
        [record] = logs.records
        self.assertEqual(record.getMessage(), "the workflow failed: no group 'guests'")
        self.assertIsNone(record.exc_info)
