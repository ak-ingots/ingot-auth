import typing as t
import unittest
from unittest import mock

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.project import AuthProject
from ingot_auth.registry.operations import AuthRenameItemParameters
from ingot_auth.sessions.presets.operations import AuthUnbindSessionAttrParameters
from ingot_auth.storages import (
    AuthAttrType,
    AuthSessionAttr,
    AuthSessionAttrSource,
    AuthSessionPreset,
    AuthSessionPresetBinding,
    AuthTag,
)
from tests import ROOT


class RegistryCacheTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.project: AuthProject = AuthMemoryProject()

    async def run_operation(self, factory: t.Any, parameters: t.Any) -> t.Any:
        operations = self.project.operations
        metadata = operations.create_metadata(ROOT, run_uid="r1")
        return await operations.runner.run(factory, parameters, metadata)

    async def test_a_registry_is_read_once_till_it_changes(self) -> None:
        tags = self.project.auth.profiles.tags
        await self.run_operation(tags.op_create, AuthTag(uid=1, name="beta"))
        storage = self.project.auth.storage.profiles.tags
        with mock.patch.object(
            type(storage), "_get_all", autospec=True, side_effect=type(storage)._get_all
        ) as read:
            self.assertEqual(await tags.get_all(), (AuthTag(uid=1, name="beta"),))
            self.assertEqual(await tags.get_all(), (AuthTag(uid=1, name="beta"),))
            self.assertEqual(read.call_count, 1)
            rename = AuthRenameItemParameters(uid=1, name="alpha")
            await self.run_operation(tags.op_rename, rename)
            self.assertEqual(await tags.get_all(), (AuthTag(uid=1, name="alpha"),))
            self.assertEqual(read.call_count, 2)
        listed = await self.run_operation(tags.op_list, None)
        self.assertEqual(listed, (AuthTag(uid=1, name="alpha"),))

    async def test_a_binding_changed_is_read_again(self) -> None:
        sessions = self.project.auth.sessions
        attr = AuthSessionAttr(
            uid=1,
            name="device",
            type=AuthAttrType.STR,
            source=AuthSessionAttrSource.CLIENT,
        )
        await self.run_operation(sessions.attrs.op_create, attr)
        await self.run_operation(
            sessions.presets.op_create, AuthSessionPreset(uid=1, name="sign_in")
        )
        self.assertEqual(await sessions.presets.get_bindings(), ())
        binding = AuthSessionPresetBinding(preset_uid=1, attr_uid=1, required=True)
        await self.run_operation(sessions.presets.op_bind, binding)
        self.assertEqual(await sessions.presets.get_bindings(), (binding,))
        unbind = AuthUnbindSessionAttrParameters(preset_uid=1, attr_uid=1)
        await self.run_operation(sessions.presets.op_unbind, unbind)
        self.assertEqual(await sessions.presets.get_bindings(), ())
