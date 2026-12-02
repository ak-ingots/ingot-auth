"""The attributes: typed values of the profiles, declared in a registry."""

__all__ = ("AuthAttrsUnit",)

import typing as t

from ingots.defaults.operations import (
    PermissionFlags,
    PermissionsSlot,
)
from ingots.puer import Factory

from ingot_auth.caches import AuthAttrCodec
from ingot_auth.registry import BaseAuthRegistryUnit
from ingot_auth.storages import AuthAttr, BaseAuthAttrsStorage

from .operations import (
    AuthCreateAttrOperation,
    AuthProvedDeleteAttrOperation,
    AuthListAttrsOperation,
    AuthRenameAttrOperation,
)


class AuthAttrsUnit(BaseAuthRegistryUnit[AuthAttr]):
    """
    The registry of the attributes: its operations, ``op_*``, which the
    commands of ``cli.auth.profiles.attrs`` run; the attributes themselves
    are in the storage of the auth.
    """

    class Flags(PermissionFlags):
        """The operations on the attributes."""

        CAN_CREATE = 1 << 0
        CAN_READ = 1 << 1
        CAN_UPDATE = 1 << 2
        CAN_DELETE = 1 << 3

    permissions = PermissionsSlot(Flags)

    op_create = Factory(AuthCreateAttrOperation)
    op_list = Factory(AuthListAttrsOperation)
    op_rename = Factory(AuthRenameAttrOperation)
    op_delete = Factory(AuthProvedDeleteAttrOperation)

    @t.override
    def _get_storage(self) -> BaseAuthAttrsStorage:
        return self.project.auth.storage.profiles.attrs

    @t.override
    def _get_codec(self) -> type[AuthAttrCodec]:
        return AuthAttrCodec
