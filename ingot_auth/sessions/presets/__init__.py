"""
The presets of the sessions: what a sign-up, a sign-in asks for of the
attributes of the sessions. A preset is an item of a registry, its bindings
link it to the attributes, many to many, each telling whether the preset
requires the attribute.
"""

__all__ = ("AuthSessionPresetsUnit",)

import typing as t

from ingots.defaults.operations import (
    PermissionFlags,
    PermissionsSlot,
)
from ingots.puer import Factory

from ingot_auth.caches import AuthSessionPresetBindingCodec, AuthSessionPresetCodec
from ingot_auth.registry import BaseAuthRegistryUnit
from ingot_auth.storages import (
    AuthSessionPreset,
    AuthSessionPresetBinding,
    BaseAuthSessionPresetsStorage,
)

from .operations import (
    AuthBindSessionAttrOperation,
    AuthCreateSessionPresetOperation,
    AuthListSessionPresetBindingsOperation,
    AuthListSessionPresetsOperation,
    AuthProvedDeleteSessionPresetOperation,
    AuthRenameSessionPresetOperation,
    AuthUnbindSessionAttrOperation,
)


class AuthSessionPresetsUnit(BaseAuthRegistryUnit[AuthSessionPreset]):
    """
    The registry of the presets of the sessions with their bindings: its
    operations, ``op_*``, which the commands of ``cli.auth.sessions.presets``
    run; the presets themselves are in the storage of the auth.
    """

    class Flags(PermissionFlags):
        """The operations on the presets of the sessions and their bindings."""

        CAN_CREATE = 1 << 0
        CAN_READ = 1 << 1
        CAN_RENAME = 1 << 2
        CAN_DELETE = 1 << 3
        CAN_BIND = 1 << 4
        CAN_UNBIND = 1 << 5

    # the key of the bindings in the cache of the registries, dropped with it
    BINDINGS_KEY: t.ClassVar[str] = "sessions.presets.bindings"

    permissions = PermissionsSlot(Flags)

    op_create = Factory(AuthCreateSessionPresetOperation)
    op_list = Factory(AuthListSessionPresetsOperation)
    op_rename = Factory(AuthRenameSessionPresetOperation)
    op_delete = Factory(AuthProvedDeleteSessionPresetOperation)
    op_bind = Factory(AuthBindSessionAttrOperation)
    op_unbind = Factory(AuthUnbindSessionAttrOperation)
    op_list_bindings = Factory(AuthListSessionPresetBindingsOperation)

    @t.final
    async def get_bindings(self) -> tuple[AuthSessionPresetBinding, ...]:
        """The bindings of the presets, from the cache, or the storage and kept."""
        storage = self._get_storage()
        return await self._get_cached(
            self.BINDINGS_KEY, AuthSessionPresetBindingCodec, storage.get_bindings
        )

    @t.override
    def _get_storage(self) -> BaseAuthSessionPresetsStorage:
        return self.project.auth.storage.sessions.presets

    @t.override
    def _get_codec(self) -> type[AuthSessionPresetCodec]:
        return AuthSessionPresetCodec

    @t.override
    def _get_cache_keys(self) -> tuple[str, ...]:
        return (*super()._get_cache_keys(), self.BINDINGS_KEY)
