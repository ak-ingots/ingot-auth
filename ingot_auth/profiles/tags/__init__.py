"""The tags: marks on the profiles, declared in a registry."""

__all__ = ("AuthTagsUnit",)

import typing as t

from ingots.defaults.operations import (
    PermissionFlags,
    PermissionsSlot,
)
from ingots.puer import Factory

from ingot_auth.caches import AuthTagCodec
from ingot_auth.registry import BaseAuthRegistryUnit
from ingot_auth.storages import AuthTag, BaseAuthTagsStorage

from .operations import (
    AuthCreateTagOperation,
    AuthProvedDeleteTagOperation,
    AuthListTagsOperation,
    AuthRenameTagOperation,
)


class AuthTagsUnit(BaseAuthRegistryUnit[AuthTag]):
    """
    The registry of the tags: its operations, ``op_*``, which the commands
    of ``cli.auth.profiles.tags`` run; the tags themselves are in the
    storage of the auth.
    """

    class Flags(PermissionFlags):
        """The operations on the tags."""

        CAN_CREATE = 1 << 0
        CAN_READ = 1 << 1
        CAN_UPDATE = 1 << 2
        CAN_DELETE = 1 << 3

    permissions = PermissionsSlot(Flags)

    op_create = Factory(AuthCreateTagOperation)
    op_list = Factory(AuthListTagsOperation)
    op_rename = Factory(AuthRenameTagOperation)
    op_delete = Factory(AuthProvedDeleteTagOperation)

    @t.override
    def _get_storage(self) -> BaseAuthTagsStorage:
        return self.project.auth.storage.profiles.tags

    @t.override
    def _get_codec(self) -> type[AuthTagCodec]:
        return AuthTagCodec
