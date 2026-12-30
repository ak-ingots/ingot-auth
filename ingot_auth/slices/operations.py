"""The operations of the slices of an archive."""

__all__ = (
    "AuthDeleteSliceOperation",
    "AuthDeleteSliceParameters",
    "AuthListSlicesOperation",
    "AuthListSlicesParameters",
)

import typing as t
from dataclasses import dataclass

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions

from ingot_auth.storages import AuthActivityAction, AuthSlice

from .data import AuthSliceDeleted

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject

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


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthDeleteSliceParameters:
    slice_uid: str


class AuthDeleteSliceOperation(BaseOperation[AuthDeleteSliceParameters, AuthSlice]):
    """
    Deletes the oldest slice of the archive, ended, its records with it,
    recorded in the activity log, its bounds and its count told; gives it.
    What is to be kept the operator exports before, by the tools of the
    storage, where the slice tells it is.

    :raises AuthSliceNotFoundError: no slice has the uid.
    :raises AuthSliceNotDeletableError: not the oldest, or not ended.
    """

    project: "AuthProject"
    parent: "BaseAuthSlicesUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_DELETE)

    @t.override
    async def _run(
        self, parameters: AuthDeleteSliceParameters, metadata: OperationMetadata
    ) -> AuthSlice:
        archive_unit = self.parent.get_archive()
        deleted = await archive_unit.delete(
            parameters.slice_uid, self.parent._get_now()
        )
        await self.project.auth.activities.record(
            self.parent,
            deleted.uid,
            AuthActivityAction.DELETE,
            metadata,
            context=AuthSliceDeleted(
                since=deleted.since, until=deleted.until, count=deleted.count
            ),
        )
        return deleted
