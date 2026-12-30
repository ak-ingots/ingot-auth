"""
The profiles: their attributes, each a unit in a slot, :mod:`.attrs`, and
what a client sees of the profile of its caller. The profiles themselves,
their identities, their secrets and the values of their attributes are kept
by the storages, :mod:`ingot_auth.storages`.
"""

__all__ = (
    "AuthGetOwnProfileOperation",
    "AuthOwnProfile",
    "AuthOwnStepUp",
    "AuthProfilesUnit",
)

import typing as t

from ingots.defaults.operations import (
    OperationsOwner,
    PermissionFlags,
    Permissions,
    PermissionsSlot,
)
from ingots.puer import Factory, Slot, Unit

from ingot_auth.access.groups import AuthGroupsOwner

from .attrs import AuthAttrNotFoundError, BaseAuthProfileAttrUnit
from .data import AuthOwnProfile, AuthOwnStepUp
from .operations import AuthGetOwnProfileOperation

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrValue
    from ingot_auth.project import AuthProject


class AuthProfilesUnit(AuthGroupsOwner, OperationsOwner, Unit):
    """
    The profiles: their attributes, none here, each bound by a slot of the
    profiles of the application, ``display_name =
    Slot(AuthDisplayNameAttrUnit)``; the profile of the caller, as its client
    sees it, with the values of the attributes it may read its own.
    """

    class Flags(PermissionFlags):
        """
        The flags of the domain of the profiles, the full name of their unit,
        ``auth.profiles``: each kept for good, as the masks are stored and sent,
        ``1 << 0`` of the values gone with them. ``auth.grp_signed_in`` grants
        a signed-in user the reading of its own profile.
        """

        CAN_READ_OWN = 1 << 1

    permissions = PermissionsSlot(Flags)

    op_get_own = Factory(AuthGetOwnProfileOperation)

    project: "AuthProject"

    @t.final
    def get_attrs(self) -> tuple[BaseAuthProfileAttrUnit[t.Any], ...]:
        """The attributes in its slots, in the order of their declaration."""
        return tuple(
            getattr(self, name)
            for name, slot in type(self).slots_iter()
            if isinstance(slot, Slot) and issubclass(slot.cls, BaseAuthProfileAttrUnit)
        )

    @t.final
    def get_attr(self, name: str) -> BaseAuthProfileAttrUnit[t.Any]:
        """
        The attribute of a full name, ``auth.profiles.display_name``.

        :raises AuthAttrNotFoundError: none has it.
        """
        for attr_unit in self.get_attrs():
            if attr_unit.full_name == name:
                return attr_unit
        raise AuthAttrNotFoundError.for_name(name)

    @t.final
    def get_signed_in_permissions(self) -> Permissions:
        """What every signed-in user may of the attributes, of each its own."""
        return Permissions(
            *(attr_unit.get_signed_in_permissions() for attr_unit in self.get_attrs())
        )

    @t.final
    async def get_own_values(
        self, profile_uid: str, permissions: "Mapping[str, int]"
    ) -> "dict[str, AuthAttrValue]":
        """
        The values of a profile its caller of ``permissions`` may read its own,
        by the full names of their attributes, in one read.
        """
        readable = {
            attr_unit.full_name: attr_unit.get_kind()
            for attr_unit in self.get_attrs()
            if Permissions(permissions).has(
                attr_unit.permissions(attr_unit.permissions.flags.CAN_READ_OWN)
            )
        }
        return await self.project.auth.storage.profiles.get_attr_values(
            profile_uid, readable
        )
