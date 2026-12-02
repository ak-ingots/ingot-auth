"""The slices of the activity log."""

__all__ = ("AuthActivitySlicesUnit",)

import typing as t

from ingot_auth.slices import BaseAuthSlicesUnit
from ingot_auth.storages import BaseAuthActivitiesStorage

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject


class AuthActivitySlicesUnit(BaseAuthSlicesUnit):
    """
    ``auth.activities.slices``: the slices of the activity log, listed by its
    auditors, ``auth.activities.grp_auditors``.
    """

    project: "AuthProject"

    @t.override
    def get_archive(self) -> BaseAuthActivitiesStorage:
        return self.project.auth.storage.activities
