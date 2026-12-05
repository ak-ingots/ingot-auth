"""The groups of the sessions: who administers them."""

__all__ = ("AuthSessionsAdminsGroup",)

import typing as t

from ingots.defaults.operations import Permissions

from ingot_auth.access.groups import AuthGroup

if t.TYPE_CHECKING:
    from . import AuthSessionsUnit


class AuthSessionsAdminsGroup(AuthGroup):
    """
    Who reads the sessions of a profile and the record of its sign-ins, who
    revokes its sessions, and who sweeps the expired ones.
    """

    parent: "AuthSessionsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        sessions = self.parent.permissions
        slices = self.parent.slices.permissions
        return (
            super()._get_permissions()
            | sessions(
                sessions.flags.CAN_LIST,
                sessions.flags.CAN_REVOKE,
                sessions.flags.CAN_SWEEP,
            )
            | slices(slices.flags.CAN_LIST)
        )
