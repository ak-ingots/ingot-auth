"""
The slices of an archive, a unit under the unit of its records,
``auth.activities.slices``: the list of the slices, a domain of permissions
of its own. The slicing is of the storage of the archive, which cuts the
slices before a transaction
(:class:`~ingot_auth.storages.BaseAuthArchiveStorage`); a change of it in
the code takes the next slice, the old ones keep their bounds.
"""

__all__ = (
    "AuthDailySlicing",
    "AuthDeleteSliceOperation",
    "AuthDeleteSliceParameters",
    "AuthListSlicesOperation",
    "AuthListSlicesParameters",
    "AuthMonthlySlicing",
    "AuthSliceDeleted",
    "AuthWeeklySlicing",
    "AuthYearlySlicing",
    "BaseAuthSlicesUnit",
    "BaseAuthSlicing",
)

import abc
import datetime
import typing as t

from ingots.defaults.operations import OperationsOwner, PermissionFlags, PermissionsSlot
from ingots.puer import Factory, Unit

from ingot_auth.storages import (
    AuthDailySlicing,
    AuthMonthlySlicing,
    AuthSlice,
    AuthWeeklySlicing,
    AuthYearlySlicing,
    BaseAuthArchiveStorage,
    BaseAuthSlicing,
)

from .data import AuthSliceDeleted
from .operations import (
    AuthDeleteSliceOperation,
    AuthDeleteSliceParameters,
    AuthListSlicesOperation,
    AuthListSlicesParameters,
)


class BaseAuthSlicesUnit(OperationsOwner, Unit):
    """
    The slices of an archive: their list, by ``CAN_LIST``, and the deletion
    of the oldest ended, by ``CAN_DELETE``, which no group of the core grants,
    so that an auditor never erases the trace it reads; :meth:`get_archive`
    the storage of the archive, of the unit that extends it.
    """

    class Flags(PermissionFlags):
        """
        The flags of the domain of the slices of an archive, the full name of
        its unit, ``auth.activities.slices``: each kept for good.
        """

        CAN_LIST = 1 << 0
        CAN_DELETE = 1 << 1  # granted by no group of the core

    permissions = PermissionsSlot(Flags)

    op_list = Factory(AuthListSlicesOperation)
    op_delete = Factory(AuthDeleteSliceOperation)

    @abc.abstractmethod
    def get_archive(self) -> BaseAuthArchiveStorage[t.Any, t.Any]:
        """The storage of the archive."""
        raise NotImplementedError(f"{type(self).__qualname__}.get_archive")

    @t.final
    async def get_current(self) -> AuthSlice | None:
        """The newest slice that began, not one cut ahead; none of an empty archive."""
        now = self._get_now()
        for kept in await self.get_archive().get_slices():
            if kept.since <= now:
                return kept
        return None

    def _get_now(self) -> datetime.datetime:
        return datetime.datetime.now(datetime.UTC)
