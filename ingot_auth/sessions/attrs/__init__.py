"""
The attributes of the sessions: typed values of what a sign-up, a sign-in
happened on, the device, the IP, declared in a registry with their sources.
"""

__all__ = (
    "AuthSessionAttrsUnit",
    "build_attr_values",
    "check_client_attr_values",
)

import typing as t

from ingots.defaults.operations import (
    PermissionFlags,
    PermissionsSlot,
)
from ingots.puer import Factory

from ingot_auth.caches import AuthSessionAttrCodec
from ingot_auth.registry import BaseAuthRegistryUnit
from ingot_auth.storages import AuthSessionAttr, BaseAuthSessionAttrsStorage

from .operations import (
    AuthCreateSessionAttrOperation,
    AuthProvedDeleteSessionAttrOperation,
    AuthListSessionAttrsOperation,
    AuthRenameSessionAttrOperation,
)
from .values import build_attr_values, check_client_attr_values


class AuthSessionAttrsUnit(BaseAuthRegistryUnit[AuthSessionAttr]):
    """
    The registry of the attributes of the sessions: its operations, ``op_*``,
    which the commands of ``cli.auth.sessions.attrs`` run; the attributes
    themselves are in the storage of the auth.
    """

    class Flags(PermissionFlags):
        """The operations on the attributes of the sessions."""

        CAN_CREATE = 1 << 0
        CAN_READ = 1 << 1
        CAN_RENAME = 1 << 2
        CAN_DELETE = 1 << 3

    permissions = PermissionsSlot(Flags)

    op_create = Factory(AuthCreateSessionAttrOperation)
    op_list = Factory(AuthListSessionAttrsOperation)
    op_rename = Factory(AuthRenameSessionAttrOperation)
    op_delete = Factory(AuthProvedDeleteSessionAttrOperation)

    @t.override
    def _get_storage(self) -> BaseAuthSessionAttrsStorage:
        return self.project.auth.storage.sessions.attrs

    @t.override
    def _get_codec(self) -> type[AuthSessionAttrCodec]:
        return AuthSessionAttrCodec
