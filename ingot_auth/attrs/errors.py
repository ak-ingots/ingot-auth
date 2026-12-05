"""The errors of the attributes."""

__all__ = ("AuthAttrInvalidError",)

import typing as t

from ingots.puer import UserError


class AuthAttrInvalidError(UserError):
    """
    A value refused by its attribute: of another kind, or failing its check.
    ``args`` are the message, the full name of the attribute and the reason,
    ``kind`` or ``check``, so the error survives pickling; create it with
    the class methods.
    """

    args: tuple[str, str, str]

    @classmethod
    def for_kind(cls, attr: str, kind: str) -> t.Self:
        """The value is not of the kind of the attribute."""
        return cls(f"{attr}: the value is not of the kind {kind}", attr, "kind")

    @classmethod
    def for_check(cls, attr: str) -> t.Self:
        """The value fails the check of the attribute."""
        return cls(f"{attr}: the value is refused by its check", attr, "check")

    @property
    def attr(self) -> str:
        return self.args[1]

    @property
    def reason(self) -> str:
        return self.args[2]

    @t.override
    def __str__(self) -> str:
        return self.args[0]
