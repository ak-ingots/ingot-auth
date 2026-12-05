"""The name a user is shown by, of the catalogue."""

__all__ = ("AuthDisplayNameAttrUnit",)

import typing as t

from ingots.defaults.operations import BaseOperation
from ingots.puer import Factories

from ingot_auth.attrs import AuthAttrPurpose

from .base import BaseAuthProfileAttrUnit
from .operations import AuthAttrChanged, AuthAttrProposed


class AuthDisplayNameAttrUnit(BaseAuthProfileAttrUnit[str]):
    """
    The name a user is shown by: not an identifier, no sign-in by it, a
    user setting its own. A text of 1 to :attr:`MAX_LENGTH` characters, none
    of control, not blank; a word refused, an application adds a policy.
    """

    PURPOSE = AuthAttrPurpose.FUNCTIONAL
    MAX_LENGTH: t.ClassVar[int] = 64

    policies = Factories[BaseOperation[AuthAttrProposed[str], t.Any]]()
    ev_changed = Factories[BaseOperation[AuthAttrChanged[str], None]]()

    @t.override
    def _check(self, value: str) -> bool:
        return (
            0 < len(value) <= self.MAX_LENGTH
            and value.strip() != ""
            and value.isprintable()
        )
