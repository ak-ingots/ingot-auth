"""The slices of the closed sessions."""

__all__ = ("AuthSessionSlicesUnit",)

import typing as t

from ingot_auth.slices import BaseAuthSlicesUnit
from ingot_auth.storages import BaseAuthClosedSessionsStorage

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject


class AuthSessionSlicesUnit(BaseAuthSlicesUnit):
    """
    ``auth.sessions.slices``: the slices of the closed sessions, the record
    of the sign-ins, listed by ``auth.sessions.grp_admins``.
    """

    project: "AuthProject"

    @t.override
    def get_archive(self) -> BaseAuthClosedSessionsStorage:
        return self.project.auth.storage.sessions.closed
