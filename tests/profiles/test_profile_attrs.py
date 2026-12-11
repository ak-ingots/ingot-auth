import datetime
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import (
    BaseOperation,
    Caller,
    OperationMetadata,
    OperationPermissionsError,
    Permissions,
)
from ingots.puer import Factories, Slot

from ingot_auth.__main__ import AuthMemoryProject, AuthMemoryUnit
from ingot_auth.activities import AuthListActivitiesParameters
from ingot_auth.attrs import AuthAttrInfo, AuthAttrInvalidError, AuthAttrPurpose
from ingot_auth.caches import AuthCaller
from ingot_auth.policies import AuthPolicyViolationError
from ingot_auth.profiles import AuthProfilesUnit
from ingot_auth.profiles.attrs import (
    AuthAttrChanged,
    AuthAttrNotFoundError,
    AuthAttrProposed,
    AuthAttrRefusedError,
    AuthDisplayNameAttrUnit,
    AuthSetAttrParameters,
    AuthSetOwnAttrParameters,
    BaseAuthProfileAttrUnit,
)
from ingot_auth.profiles.hashes import build_profile_hash
from ingot_auth.storages import (
    AuthActivityAction,
    AuthProfile,
    AuthProfileNotFoundError,
)

from tests import ROOT, OperationsMixin, find_activities, masks

NOW: t.Final = datetime.datetime(2026, 12, 5, tzinfo=datetime.UTC)
SEEN: list[AuthAttrChanged[str]] = []


class NoDarnPolicy(BaseOperation[AuthAttrProposed[str], None]):
    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(
        self, parameters: AuthAttrProposed[str], metadata: OperationMetadata
    ) -> None:
        if "darn" in parameters.value.lower():
            raise AuthPolicyViolationError.for_policy("no_darn")


class SeenNames(BaseOperation[AuthAttrChanged[str], None]):
    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(
        self, parameters: AuthAttrChanged[str], metadata: OperationMetadata
    ) -> None:
        SEEN.append(parameters)


class AppDisplayNameAttrUnit(AuthDisplayNameAttrUnit):
    policies = Factories[BaseOperation[AuthAttrProposed[str], t.Any]](
        *AuthDisplayNameAttrUnit.policies.classes, NoDarnPolicy
    )
    ev_changed = Factories[BaseOperation[AuthAttrChanged[str], None]](SeenNames)


class AppLevelAttrUnit(BaseAuthProfileAttrUnit[int]):
    """The level of a player: the game sets it, the player reads it."""

    PURPOSE = AuthAttrPurpose.FUNCTIONAL
    policies = Factories[BaseOperation[AuthAttrProposed[int], t.Any]]()
    ev_changed = Factories[BaseOperation[AuthAttrChanged[int], None]]()

    @t.override
    def _get_signed_in_permissions(self) -> Permissions:
        return self.permissions(self.permissions.flags.CAN_READ_OWN)


class AppProfilesUnit(AuthProfilesUnit):
    display_name = Slot(AppDisplayNameAttrUnit)
    level = Slot(AppLevelAttrUnit)


class AppAuthUnit(AuthMemoryUnit):
    profiles = Slot(AppProfilesUnit)


class AppProject(AuthMemoryProject):
    auth = Slot(AppAuthUnit)


class ProfileAttrsTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    project: AppProject

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        SEEN.clear()
        self.project = AppProject()
        self.profiles = self.project.auth.profiles
        for uid in ("a1", "b2"):
            await self.project.auth.storage.profiles.create(
                AuthProfile(uid=uid, created_at=NOW)
            )
        opened = await self.project.auth.sessions.open("a1", "nickname")
        self.token = opened.token
        self.alice = await self.project.auth.sessions.authenticate(opened.token)

    async def set_own(self, attr: t.Any, value: object, caller: Caller) -> None:
        await self.run_operation(
            attr.op_set_own,
            AuthSetOwnAttrParameters(value=t.cast(t.Any, value)),
            caller,
        )

    async def test_the_profiles_have_the_attributes_they_bind(self) -> None:
        self.assertEqual(
            [attr.full_name for attr in self.profiles.get_attrs()],
            ["auth.profiles.display_name", "auth.profiles.level"],
        )
        self.assertIs(
            self.profiles.get_attr("auth.profiles.level"), self.profiles.level
        )
        with self.assertRaises(AuthAttrNotFoundError) as error:
            self.profiles.get_attr("auth.profiles.avatar")
        self.assertEqual(error.exception.name, "auth.profiles.avatar")
        self.assertIn("auth.profiles.avatar", str(error.exception))

    async def test_a_user_sets_its_own_name_and_sees_it(self) -> None:
        await self.set_own(self.profiles.display_name, "Alice", self.alice)
        await self.project.events.join()
        own = await self.run_operation(self.profiles.op_get_own, None, self.alice)
        self.assertEqual(own.attr_values, {"auth.profiles.display_name": "Alice"})
        self.assertEqual(
            SEEN,
            [
                AuthAttrChanged(
                    profile_uid="a1",
                    attr="auth.profiles.display_name",
                    old=None,
                    new="Alice",
                )
            ],
        )
        # recorded, its callers forgotten: the hash of the next request differs
        (record,) = await find_activities(
            self.project,
            AuthListActivitiesParameters(entity_type="auth.profiles.display_name"),
        )
        self.assertEqual(
            (record.action, record.entity_uid, record.who),
            (AuthActivityAction.UPDATE, "a1", "a1"),
        )
        again = await self.project.auth.sessions.authenticate(self.token)
        self.assertNotEqual(again.profile_hash, self.alice.profile_hash)
        # unset; set again alike, no event
        await self.set_own(self.profiles.display_name, None, again)
        await self.set_own(self.profiles.display_name, None, again)
        await self.project.events.join()
        self.assertEqual(len(SEEN), 2)
        self.assertIsNone(await self.profiles.display_name.get_value("a1"))

    async def test_a_value_is_checked_by_its_kind_its_check_and_its_policies(
        self,
    ) -> None:
        name = self.profiles.display_name
        for value, error_cls in (
            (7, AuthAttrInvalidError),
            (" ", AuthAttrInvalidError),
            ("a\nb", AuthAttrInvalidError),
            ("x" * 65, AuthAttrInvalidError),
            ("Darn it", AuthAttrRefusedError),
        ):
            with self.subTest(value=value):
                with self.assertRaises(error_cls):
                    await self.set_own(name, value, self.alice)
        with self.assertRaises(AuthAttrRefusedError) as refused:
            await self.set_own(name, "darn", self.alice)
        self.assertEqual(
            (refused.exception.attr, refused.exception.policies),
            ("auth.profiles.display_name", ("no_darn",)),
        )
        self.assertIn("no_darn", str(refused.exception))
        self.assertIsNone(await name.get_value("a1"))

    async def test_the_level_is_read_by_its_user_set_by_the_server(self) -> None:
        level = self.profiles.level
        with self.assertRaises(OperationPermissionsError):
            await self.set_own(level, 99, self.alice)
        metadata = self.project.operations.create_metadata(
            caller=self.project.auth.get_caller()
        )
        await level.set_value("a1", 3, metadata)
        again = await self.project.auth.sessions.authenticate(self.token)
        own = await self.run_operation(self.profiles.op_get_own, None, again)
        self.assertEqual(own.attr_values, {"auth.profiles.level": 3})
        self.assertEqual(level.get_kind(), int)

    async def test_the_support_sets_any_a_user_not(self) -> None:
        name = self.profiles.display_name
        support = Caller(
            uid="support", permissions=masks({"auth.profiles.display_name": 4})
        )
        parameters = AuthSetAttrParameters(profile_uid="b2", value="Bob")
        await self.run_operation(name.op_set, parameters, support)
        self.assertEqual(await name.get_value("b2"), "Bob")
        with self.assertRaises(OperationPermissionsError):
            await self.run_operation(name.op_set, parameters, self.alice)
        with self.assertRaises(AuthProfileNotFoundError):
            await self.run_operation(
                name.op_set, AuthSetAttrParameters(profile_uid="c3", value="C"), ROOT
            )
        await self.run_operation(
            name.op_set, AuthSetAttrParameters(profile_uid="b2", value=None), ROOT
        )
        self.assertIsNone(await name.get_value("b2"))

    async def test_a_caller_of_no_profile_sets_none_its_own(self) -> None:
        with self.assertRaises(AuthProfileNotFoundError):
            await self.set_own(self.profiles.display_name, "Root", ROOT)

    async def test_a_signed_in_user_reads_and_sets_its_own(self) -> None:
        self.assertEqual(
            self.profiles.get_signed_in_permissions(),
            masks({"auth.profiles.display_name": 3, "auth.profiles.level": 1}),
        )
        self.assertTrue(
            self.alice.permissions.has(self.profiles.get_signed_in_permissions())
        )
        self.assertIsInstance(self.alice, AuthCaller)

    async def test_the_metadata_gives_the_attributes_read_their_own(self) -> None:
        metadata = await self.run_operation(self.project.auth.metadata.op_get, None)
        self.assertEqual(
            metadata.profile_attrs,
            (
                AuthAttrInfo(
                    name="auth.profiles.display_name",
                    kind="str",
                    purpose=AuthAttrPurpose.FUNCTIONAL,
                ),
                AuthAttrInfo(
                    name="auth.profiles.level",
                    kind="int",
                    purpose=AuthAttrPurpose.FUNCTIONAL,
                ),
            ),
        )


class ProfileHashTestCase(unittest.TestCase):
    def test_the_hash_changes_with_a_value_of_any_kind(self) -> None:
        hashes = {
            build_profile_hash(values, {}, ())
            for values in (
                {},
                {"app.birthday": datetime.date(1990, 2, 14)},
                {"app.birthday": datetime.date(1990, 2, 15)},
                {"app.seen_at": NOW},
                {"app.level": 3},
            )
        }
        self.assertEqual(len(hashes), 5)
