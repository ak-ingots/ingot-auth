"""The operation of the read of the activity log."""

__all__ = (
    "AuthListActivitiesOperation",
    "AuthListActivitiesParameters",
)

import typing as t
from dataclasses import dataclass

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions

from ingot_auth.storages import AuthActivityQuery, AuthActivityRecord

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject

    from . import AuthActivitiesUnit


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthListActivitiesParameters(AuthActivityQuery):
    """
    What the activities read match, as :class:`AuthActivityQuery` tells, in
    the slice ``slice_uid``, the newest that began if none.
    """

    slice_uid: str | None = None


class AuthListActivitiesOperation(
    BaseOperation[AuthListActivitiesParameters, tuple[AuthActivityRecord, ...]]
):
    """
    The activities of a slice the parameters match, the newest first, as
    many as its limit; none of an empty log.

    :raises AuthSliceNotFoundError: no slice has the uid.
    :raises ValueError: the limit is below 1.
    """

    project: "AuthProject"
    parent: "AuthActivitiesUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_READ)

    @t.override
    async def _run(
        self, parameters: AuthListActivitiesParameters, metadata: OperationMetadata
    ) -> tuple[AuthActivityRecord, ...]:
        if parameters.limit < 1:  # no limit at all to MongoDB
            raise ValueError(f"a limit of {parameters.limit}")
        slices_unit = self.parent.slices
        slice_uid = parameters.slice_uid
        if slice_uid is None:
            if (current := await slices_unit.get_current()) is None:
                return ()
            slice_uid = current.uid
        query: AuthActivityQuery = parameters
        return await slices_unit.get_archive().find(slice_uid, query)
