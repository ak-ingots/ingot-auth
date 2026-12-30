import dataclasses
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
from ingot_auth.attrs import AuthAttrInfo, AuthAttrInvalidError, AuthAttrPurpose
from ingot_auth.callers import AuthCaller, AuthNotSignedInError
from ingot_auth.contrib.storages.memory import AuthMemoryActivitiesStorage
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
from ingot_auth.step_up import AuthPasswordProof
from ingot_auth.step_up.pin import AuthPinProof
from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthProfile,
    AuthProfileNotFoundError,
)

from tests import ROOT, OperationsMixin, find_activities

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
        if parameters.value == "Unknown":
            raise OSError("the list of the names is gone")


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


class AppTrustAttrUnit(AppLevelAttrUnit):
    """What the moderators think of a player, who may not know."""

    @t.override
    def _get_signed_in_permissions(self) -> Permissions:
        return Permissions()


class AppProfilesUnit(AuthProfilesUnit):
    display_name = Slot(AppDisplayNameAttrUnit)
    level = Slot(AppLevelAttrUnit)
    trust = Slot(AppTrustAttrUnit)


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

    async def set(
        self, attr: t.Any, uid: str, value: object, caller: Caller = ROOT
    ) -> None:
        parameters = AuthSetAttrParameters(profile_uid=uid, value=t.cast(t.Any, value))
        await self.run_operation(attr.op_set, parameters, caller)

    async def test_the_profiles_have_the_attributes_they_bind(self) -> None:
        self.assertEqual(
            [attr_unit.full_name for attr_unit in self.profiles.get_attrs()],
            [
                "auth.profiles.display_name",
                "auth.profiles.level",
                "auth.profiles.trust",
            ],
        )
        self.assertIs(
            self.profiles.get_attr("auth.profiles.level"), self.profiles.level
        )
        with self.assertRaises(AuthAttrNotFoundError) as error:
            self.profiles.get_attr("auth.profiles.avatar")
        self.assertEqual(error.exception.name, "auth.profiles.avatar")
        self.assertIn("auth.profiles.avatar", str(error.exception))

    async def get_own(self) -> tuple[AuthCaller, t.Any]:
        """The next request of a1: its caller, its profile."""
        caller = await self.project.auth.sessions.authenticate(self.token)
        own = await self.run_operation(self.profiles.op_get_own, None, caller)
        return caller, own

    async def test_a_name_set_shows_on_the_next_request(self) -> None:
        await self.set_own(self.profiles.display_name, "Alice", self.alice)
        caller, own = await self.get_own()
        self.assertEqual(own.attr_values, {"auth.profiles.display_name": "Alice"})
        self.assertEqual(own.hash, caller.profile_hash)
        self.assertNotEqual(caller.profile_hash, self.alice.profile_hash)
        await self.set_own(self.profiles.display_name, None, caller)
        caller, own = await self.get_own()
        self.assertEqual(own.attr_values, {})
        self.assertEqual(caller.profile_hash, self.alice.profile_hash)

    async def test_a_change_is_recorded_and_published_if_it_is_one(self) -> None:
        name_unit = self.profiles.display_name
        for value in ("Alice", "Alice", None, None):
            await self.set_own(name_unit, value, self.alice)
        await self.project.events.join()
        changed = AuthAttrChanged(
            profile_uid="a1", attr="auth.profiles.display_name", old=None, new="Alice"
        )
        self.assertEqual(
            SEEN, [changed, dataclasses.replace(changed, old="Alice", new=None)]
        )
        # that it was set, not to what: the log keeps no personal data
        records = await find_activities(
            self.project, AuthActivityQuery(entity_type="auth.profiles.display_name")
        )
        self.assertEqual(
            {(r.action, r.entity_uid, r.who, repr(r.context)) for r in records},
            {(AuthActivityAction.UPDATE, "a1", "a1", "{}")},
        )

    async def test_a_change_not_recorded_is_not_kept(self) -> None:
        name_unit = self.profiles.display_name
        with mock.patch.object(
            AuthMemoryActivitiesStorage, "_append", side_effect=OSError("gone")
        ):
            with self.assertRaises(OSError):
                await self.set_own(name_unit, "Alice", self.alice)
        self.assertIsNone(await name_unit.get_value("a1"))
        await self.project.events.join()
        self.assertEqual(SEEN, [])

    async def test_a_value_invalid_is_refused_whoever_sets_it(self) -> None:
        name_unit = self.profiles.display_name
        for value, error_cls in (
            (7, AuthAttrInvalidError),
            (" ", AuthAttrInvalidError),
            ("a\nb", AuthAttrInvalidError),
            ("x" * 65, AuthAttrInvalidError),
            ("Darn it", AuthAttrRefusedError),
        ):
            with self.subTest(value=value):
                with self.assertRaises(error_cls):
                    await self.set_own(name_unit, value, self.alice)
                with self.assertRaises(error_cls):
                    await self.set(name_unit, "a1", value)
        self.assertIsNone(await name_unit.get_value("a1"))
        await self.set_own(name_unit, "x" * 64, self.alice)

    async def test_a_refusal_names_its_policies_a_failure_is_none(self) -> None:
        name_unit = self.profiles.display_name
        with self.assertRaises(AuthAttrRefusedError) as refused:
            await self.set_own(name_unit, "darn", self.alice)
        self.assertEqual(
            (refused.exception.attr, refused.exception.policies),
            ("auth.profiles.display_name", ("no_darn",)),
        )
        self.assertIn("no_darn", str(refused.exception))
        with self.assertRaises(ExceptionGroup) as failed:
            await self.set_own(name_unit, "Unknown", self.alice)
        self.assertIsInstance(failed.exception.exceptions[0], OSError)
        self.assertIsNone(await name_unit.get_value("a1"))

    async def test_a_user_reads_and_sets_what_each_attribute_grants(self) -> None:
        metadata = self.project.operations.create_metadata(caller=ROOT)
        for attr_unit in (self.profiles.level, self.profiles.trust):
            with self.assertRaises(OperationPermissionsError):
                await self.set_own(attr_unit, 99, self.alice)
            await attr_unit.set_value("a1", 3, metadata)  # the server, by itself
        # its trust neither told nor known to be there
        _, own = await self.get_own()
        self.assertEqual(own.attr_values, {"auth.profiles.level": 3})
        told = await self.run_operation(self.project.auth.metadata.op_get, None)
        self.assertEqual(
            told.profile_attrs,
            tuple(
                AuthAttrInfo(name=name, kind=kind, purpose=AuthAttrPurpose.FUNCTIONAL)
                for name, kind in (
                    ("auth.profiles.display_name", "str"),
                    ("auth.profiles.level", "int"),
                )
            ),
        )
        self.assertEqual(
            self.profiles.get_signed_in_permissions(),
            {"auth.profiles.display_name": 3, "auth.profiles.level": 1},
        )

    async def test_the_support_sets_any_a_user_not(self) -> None:
        name_unit = self.profiles.display_name
        support = Caller(
            uid="support", permissions=Permissions({"auth.profiles.display_name": 4})
        )
        await self.set(name_unit, "b2", "Bob", support)
        self.assertEqual(await name_unit.get_value("b2"), "Bob")
        with self.assertRaises(OperationPermissionsError):
            await self.set(name_unit, "b2", "Eve", self.alice)
        with self.assertRaises(AuthProfileNotFoundError):
            await self.set(name_unit, "c3", "C")
        await self.set(name_unit, "b2", None)
        self.assertIsNone(await name_unit.get_value("b2"))

    async def test_a_caller_of_no_session_has_no_profile_of_its_own(self) -> None:
        # not even that of its uid: a command names its caller as it likes
        caller = Caller(uid="b2", is_root=True)
        with self.assertRaises(AuthNotSignedInError):
            await self.set_own(self.profiles.display_name, "Root", caller)
        self.assertIsNone(await self.profiles.display_name.get_value("b2"))
        with self.assertRaises(AuthNotSignedInError):
            await self.run_operation(self.profiles.op_get_own, None, caller)


class ProfileHashTestCase(unittest.TestCase):
    def test_the_hash_changes_with_all_a_client_sees(self) -> None:
        password, pin = AuthPasswordProof, AuthPinProof
        hashes = [
            build_profile_hash({}, {}, ()),
            build_profile_hash({"app.birthday": NOW.date()}, {}, ()),
            build_profile_hash({"app.birthday": NOW}, {}, ()),
            build_profile_hash({"app.level": 3}, {}, ()),
            build_profile_hash({"app.level": "3"}, {}, ()),
            build_profile_hash({"app.rank": 3}, {}, ()),
            build_profile_hash({}, {"app": 1}, ()),
            build_profile_hash({}, {"app": 3}, ()),
            build_profile_hash({}, {}, (password,)),
            build_profile_hash({}, {}, (password, pin)),
            build_profile_hash({}, {}, (password, pin), (pin,)),
        ]
        self.assertEqual(len(set(hashes)), len(hashes))

    def test_the_hash_is_of_no_order(self) -> None:
        self.assertEqual(
            build_profile_hash({"a": 1, "b": 2}, {"c": 1, "d": 1}, ()),
            build_profile_hash({"b": 2, "a": 1}, {"d": 1, "c": 1}, ()),
        )
