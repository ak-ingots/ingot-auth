"""The operations of the slices of an archive."""

__all__ = ("AuthListSlicesOperation", "AuthListSlicesParameters")

import typing as t
from dataclasses import dataclass

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions

from ingot_auth.storages import AuthSlice

if t.TYPE_CHECKING:
    from . import BaseAuthSlicesUnit


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthListSlicesParameters:
    """None: every slice of the archive."""


class AuthListSlicesOperation(
    BaseOperation[AuthListSlicesParameters, tuple[AuthSlice, ...]]
):
    """The slices of the archive, the newest first, a slice cut ahead too."""

    parent: "BaseAuthSlicesUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_LIST)

    @t.override
    async def _run(
        self, parameters: AuthListSlicesParameters, metadata: OperationMetadata
    ) -> tuple[AuthSlice, ...]:
        return await self.parent.get_archive().get_slices()
