import os
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import Permissions
from ingots.puer import Slot, Unit

from ingot_auth.__main__ import AuthMemoryProject, AuthMemoryUnit
from ingot_auth.access.groups import (
    AuthGroup,
    AuthGroupNotFoundError,
    AuthGroupsOwner,
    AuthGroupsUnit,
    AuthSignedInGroup,
)
from ingot_auth.methods import AuthMethodsUnit
from ingot_auth.profiles import AuthProfilesUnit
from ingot_auth.profiles.attrs import AuthDisplayNameAttrUnit
from ingot_auth.step_up import AuthStepUpUnit
from ingot_auth.step_up.pin import AuthPinUnit
from ingot_auth.testing.methods import AuthTestingMethod

from tests import CommandsMixin, OperationsMixin
from tests.access import AppAdminsGroup, AppProject, ShopBuyersGroup, ShopUnit

# the masks as numbers: they are stored and sent, a flag keeps its bit for good
CORE_GROUPS: t.Final = [
    (
        "auth.grp_signed_in",
        {"auth.sessions": 3, "auth.profiles": 2, "auth.methods.password": 1},
    ),
    ("auth.grp_system", {"auth.sign_up": 1, "auth.sign_in": 1, "auth.metadata": 1}),
    ("auth.sessions.grp_admins", {"auth.sessions": 28, "auth.sessions.slices": 1}),
    (
        "auth.activities.grp_auditors",
        {"auth.activities": 1, "auth.activities.slices": 1},
    ),
]


class GreetingSignedInGroup(AuthSignedInGroup):
    """An addon granting every signed-in user."""

    @t.override
    def _get_permissions(self) -> Permissions:
        return super()._get_permissions() | Permissions({"greeting": 1})


class FarewellSignedInGroup(AuthSignedInGroup):
    pass


class GreetingAuthUnit(AuthMemoryUnit):
    grp_signed_in = Slot(GreetingSignedInGroup)


class FarewellAuthUnit(AuthMemoryUnit):
    grp_signed_in = Slot(FarewellSignedInGroup)


class FullMethodsUnit(AuthMethodsUnit):
    testing = Slot(AuthTestingMethod)


class FullProfilesUnit(AuthProfilesUnit):
    display_name = Slot(AuthDisplayNameAttrUnit)


class FullStepUpUnit(AuthStepUpUnit):
    pin = Slot(AuthPinUnit)


class FullAuthUnit(GreetingAuthUnit):
    methods = Slot(FullMethodsUnit)
    profiles = Slot(FullProfilesUnit)
    step_up = Slot(FullStepUpUnit)


class FullProject(AuthMemoryProject):
    """An auth of a method, an attribute and a PIN, with the greeting."""

    auth = Slot(FullAuthUnit)


def get_digest(project_cls: type[AuthMemoryProject]) -> str:
    project = project_cls()
    return project.auth.access.groups.get_digest()


class GroupsTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    project: AppProject

    @t.override
    def setUp(self) -> None:
        self.project = AppProject()
        self.groups = self.project.auth.access.groups

    async def test_the_groups_are_listed_by_the_walk_each_with_its_grants(self) -> None:
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        listed = await self.run_operation(self.groups.op_list, None)
        self.assertEqual(
            [(group.name, group.permissions) for group in listed],
            [
                *CORE_GROUPS,
                ("shop.grp_buyers", {"shop": 1}),
                ("articles.grp_editors", {"articles": 2}),
                # both addons and the application grant to it
                (
                    "app.grp_admins",
                    {"shop": 2, "articles": 1, "auth.access.members": 3},
                ),
            ],
        )

    def test_a_group_is_got_by_its_full_name_alone(self) -> None:
        self.assertIs(
            self.groups.get("articles.grp_editors"), self.project.articles.grp_editors
        )
        for name in ("guests", "shop.buyers", "grp_buyers", "shop", ""):
            with self.subTest(name=name):
                with self.assertRaises(AuthGroupNotFoundError) as error:
                    self.groups.get(name)
                self.assertEqual(error.exception.name, name)
                self.assertEqual(str(error.exception), f"no group {name!r}")

    def test_every_signed_in_user_has_what_the_parts_of_the_auth_grant(self) -> None:
        project = FullProject()
        self.assertEqual(
            project.auth.grp_signed_in.get_permissions(),
            {
                "auth.sessions": 3,
                "auth.profiles": 2,
                "auth.methods.password": 1,
                "auth.methods.testing": 2,
                "auth.profiles.display_name": 3,
                "auth.step_up.pin": 1,
                "greeting": 1,
            },
        )

    def test_the_digest_tells_what_the_groups_grant_once(self) -> None:
        digest = self.groups.get_digest()
        self.assertEqual(get_digest(AppProject), digest)
        with mock.patch.object(
            ShopBuyersGroup, "_get_permissions", return_value=Permissions({"shop": 3})
        ):
            self.assertNotEqual(get_digest(AppProject), digest)
            self.assertEqual(self.groups.get_digest(), digest)  # computed once

    def test_the_digest_tells_a_group_renamed(self) -> None:
        class AdminsUnit(AuthGroupsOwner):
            grp_admins = Slot(AuthGroup)

        class KeepersUnit(AuthGroupsOwner):
            grp_keepers = Slot(AuthGroup)

        class AdminsProject(AuthMemoryProject):
            app = Slot(AdminsUnit)

        class KeepersProject(AuthMemoryProject):
            app = Slot(KeepersUnit)

        self.assertNotEqual(get_digest(AdminsProject), get_digest(KeepersProject))

    def test_a_group_held_by_two_bases_must_be_joined(self) -> None:
        # refused by mypy too
        with self.assertRaisesRegex(TypeError, "grp_signed_in"):

            class UnjoinedAuthUnit(  # type: ignore[misc]
                GreetingAuthUnit, FarewellAuthUnit
            ):
                pass

    def test_the_groups_unit_holds_no_group(self) -> None:
        with self.assertRaisesRegex(TypeError, "WrongGroupsUnit.grp_admins"):

            class WrongGroupsUnit(AuthGroupsUnit):
                grp_admins = Slot(AppAdminsGroup)

    def test_a_plain_unit_hides_its_groups_and_those_under_it(self) -> None:
        class PlainUnit(Unit):
            grp_buyers = Slot(ShopBuyersGroup)
            shop = Slot(ShopUnit)

        class PlainProject(AuthMemoryProject):
            plain = Slot(PlainUnit)

        project = PlainProject()
        groups_unit = project.auth.access.groups
        self.assertEqual(
            groups_unit.get_names(), tuple(name for name, _ in CORE_GROUPS)
        )
        for name in ("plain.grp_buyers", "plain.shop.grp_buyers"):
            with self.assertRaises(AuthGroupNotFoundError):
                groups_unit.get(name)


class GroupsCommandsTestCase(CommandsMixin, unittest.TestCase):
    PROJECT = AuthMemoryProject

    def test_the_groups_are_printed_with_their_grants_sorted(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))
        self.assertEqual(
            self.run_project("auth", "access", "groups", "list"),
            (
                0,
                "auth.grp_signed_in\tauth.methods.password=1"
                "\tauth.profiles=2\tauth.sessions=3\n"
                "auth.grp_system\tauth.metadata=1\tauth.sign_in=1\tauth.sign_up=1\n"
                "auth.sessions.grp_admins\tauth.sessions=28\tauth.sessions.slices=1\n"
                "auth.activities.grp_auditors\tauth.activities=1"
                "\tauth.activities.slices=1\n",
            ),
        )
