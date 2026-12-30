"""The errors of the values of the attributes as messages."""

__all__ = ("AuthAttrValueInvalidError",)

import typing as t

from ingots.puer import UserError


class AuthAttrValueInvalidError(UserError):
    """
    A message of a value of no value of a kind: none given, a decimal not
    one, a date of no day, a time out of range, an enum not known, or two of
    one attribute. ``args`` are the message and the name of the attribute, or
    of the field of a request; create it with :meth:`for_name`.
    """

    args: tuple[str, str]

    @classmethod
    def for_name(cls, name: str) -> t.Self:
        return cls(f"{name}: no value of a kind", name)

    @property
    def name(self) -> str:
        return self.args[1]

    @t.override
    def __str__(self) -> str:
        return self.args[0]
