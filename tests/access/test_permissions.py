import contextlib
import datetime
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import OperationPermissionsError, Permissions

from ingot_auth.activities import AuthListActivitiesParameters
from ingot_auth.callers import AuthCaller
from ingot_auth.profiles.attrs import AuthSetAttrParameters, AuthSetOwnAttrParameters
from ingot_auth.slices import AuthDeleteSliceParameters, AuthListSlicesParameters
from ingot_auth.storages import AuthMembership, AuthProfile, AuthSliceNotFoundError

from tests import OperationsMixin
from tests.access.test_groups import FullProject

EVERY_FLAG: t.Final = 0xFF


class OperationPermissionsTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    """Each operation asks one flag, refused with all the others."""

    async def may(
        self, factory: t.Any, parameters: t.Any, masks: dict[str, int]
    ) -> bool:
        permissions = Permissions(masks)
        caller = AuthCaller(
            uid="a1", session_uid="s1", permissions=permissions, profile_hash=""
        )
        try:
            # after the permissions: the log has no slice to delete
            with contextlib.suppress(AuthSliceNotFoundError):
                await self.run_operation(factory, parameters, caller)
        except OperationPermissionsError:
            return False
        return True

    async def test_each_operation_asks_its_flag(self) -> None:
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.project = FullProject()
        auth_unit = self.project.auth
        now = datetime.datetime.now(datetime.UTC)
        await auth_unit.storage.profiles.create(AuthProfile(uid="a1", created_at=now))
        members_unit, slices_unit = (
            auth_unit.access.members,
            auth_unit.activities.slices,
        )
        name_unit = auth_unit.profiles.display_name
        admin = AuthMembership(group="auth.sessions.grp_admins", profile_uid="a1")
        # the masks as numbers: stored and sent, a flag keeps its bit for good
        asked: list[tuple[t.Any, t.Any, str, int]] = [
            (auth_unit.access.groups.op_list, None, "auth.access.groups", 1),
            (members_unit.op_add, admin, "auth.access.members", 1),
            (members_unit.op_remove, admin, "auth.access.members", 2),
            (members_unit.op_list, admin.group, "auth.access.members", 4),
            (members_unit.op_list_groups, "a1", "auth.access.members", 4),
            (
                auth_unit.activities.op_list,
                AuthListActivitiesParameters(),
                "auth.activities",
                1,
            ),
            (
                slices_unit.op_list,
                AuthListSlicesParameters(),
                "auth.activities.slices",
                1,
            ),
            (
                slices_unit.op_delete,
                AuthDeleteSliceParameters(slice_uid="2026"),
                "auth.activities.slices",
                2,
            ),
            (auth_unit.metadata.op_get, None, "auth.metadata", 1),
            (auth_unit.profiles.op_get_own, None, "auth.profiles", 2),
            (
                name_unit.op_set_own,
                AuthSetOwnAttrParameters(value="Al"),
                name_unit.full_name,
                2,
            ),
            (
                name_unit.op_set,
                AuthSetAttrParameters(profile_uid="a1", value="Al"),
                name_unit.full_name,
                4,
            ),
        ]
        domains = {domain for _, _, domain, _ in asked}
        for factory, parameters, domain, flag in asked:
            with self.subTest(domain=domain, flag=flag, parameters=parameters):
                others = dict.fromkeys(domains, EVERY_FLAG) | {
                    domain: EVERY_FLAG - flag
                }
                self.assertTrue(await self.may(factory, parameters, {domain: flag}))
                self.assertFalse(await self.may(factory, parameters, others))
