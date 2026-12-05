"""
The profiles: what a client sees of the profile of its caller. The profiles
themselves, their identities and their secrets are kept by the storages,
:mod:`ingot_auth.storages`.
"""

__all__ = (
    "AuthGetOwnProfileOperation",
    "AuthOwnProfile",
    "AuthOwnStepUp",
    "AuthProfilesUnit",
)

from ingots.defaults.operations import (
    OperationsOwner,
    PermissionFlags,
    PermissionsSlot,
)
from ingots.puer import Factory, Unit

from ingot_auth.access.groups import AuthGroupsOwner

from .data import AuthOwnProfile, AuthOwnStepUp
from .operations import AuthGetOwnProfileOperation


class AuthProfilesUnit(AuthGroupsOwner, OperationsOwner, Unit):
    """The profiles: the profile of the caller, as its client sees it."""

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
