"""The groups: what each grants, declared in the code."""

__all__ = ("AuthGroup", "AuthSignedInGroup", "AuthSystemGroup")

import typing as t

from ingots.defaults.operations import Permissions
from ingots.puer import Entity

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject


class AuthGroup(Entity):
    """
    A group of the users, in a slot of a unit of its domain, an
    :class:`~.AuthGroupsOwner`, the slot prefixed ``grp_``: its name is its
    full name, where it is, ``shop.grp_buyers``, the scripts and the
    memberships naming it. What a group grants is of its hook,
    :meth:`_get_permissions`, nothing here: each class adds its own to
    ``super()``, so that an addon and the application grant to the same
    group, the application declaring the class that joins them; a class in
    no slot is a mixin of what it grants, for a group an application
    declares.
    """

    project: "AuthProject"

    @t.final
    def get_name(self) -> str:
        """The name of the group, its full name."""
        return self.full_name

    @t.final
    def get_permissions(self) -> Permissions:
        """What the group grants: the union of the hooks of its classes."""
        return self._get_permissions()

    def _get_permissions(self) -> Permissions:
        """What the class grants, with ``super()``: nothing here."""
        return Permissions()


class AuthSignedInGroup(AuthGroup):
    """
    The group of every signed-in user, of the core, a member none stored,
    in the slot ``grp_signed_in`` of the auth. It grants what the methods
    give a signed-in user by their toggles, the ``CAN_SIGN_IN`` of each
    method open, the listing and the revoking of its own sessions, the
    reading of its own profile, what each attribute of the profiles grants
    of its own, the change of its own password and the management of the
    secrets of its kinds of the step-up; what an application and its addons
    grant every signed-in user, they add by the hook, the application
    declaring the class that joins them in the slot.
    """

    @t.override
    def _get_permissions(self) -> Permissions:
        auth_unit = self.project.auth
        sessions = auth_unit.sessions.permissions
        profiles = auth_unit.profiles.permissions
        password = auth_unit.methods.password.permissions
        return (
            super()._get_permissions()
            | auth_unit.methods.get_signed_in_permissions()
            | sessions(sessions.flags.CAN_LIST_OWN, sessions.flags.CAN_REVOKE_OWN)
            | profiles(profiles.flags.CAN_READ_OWN)
            | auth_unit.profiles.get_signed_in_permissions()
            | password(password.flags.CAN_CHANGE_OWN)
            | auth_unit.step_up.get_signed_in_permissions()
        )


class AuthSystemGroup(AuthGroup):
    """
    The group of the server acting by itself, of the core, a member none
    stored, in the slot ``grp_system`` of the auth: the caller
    ``auth.system``, :meth:`~ingot_auth.auth.AuthUnit.get_caller`, has what
    it grants, a call of the API bearing no token running as it. It grants
    the least that such a call needs, as the units of the auth tell it: the
    flags of the sign-up and of the sign-in, those of the methods their
    toggles open, the reading of the metadata; what an application and its
    addons grant it, they add by the hook, or take, the metadata closed for
    one, the application declaring the class that joins them in the slot. A
    signed-in user is not a member: it has what its groups grant.
    """

    @t.override
    def _get_permissions(self) -> Permissions:
        auth_unit = self.project.auth
        return (
            super()._get_permissions()
            | auth_unit.sign_up.get_anonymous_permissions()
            | auth_unit.sign_in.get_anonymous_permissions()
            | auth_unit.methods.get_anonymous_permissions()
            | auth_unit.metadata.get_anonymous_permissions()
        )
