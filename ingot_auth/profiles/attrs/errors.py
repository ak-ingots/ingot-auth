"""The errors of the attributes of the profiles."""

__all__ = ("AuthAttrNotFoundError", "AuthAttrRefusedError")

import typing as t

from ingots.puer import UserError


class AuthAttrNotFoundError(UserError):
    """
    No attribute of the profiles has the name. ``args`` are the message and
    the name; create it with :meth:`for_name`.
    """

    args: tuple[str, str]

    @classmethod
    def for_name(cls, name: str) -> t.Self:
        return cls(f"no attribute {name!r} of the profiles", name)

    @property
    def name(self) -> str:
        return self.args[1]

    @t.override
    def __str__(self) -> str:
        return self.args[0]


class AuthAttrRefusedError(UserError):
    """
    A value refused by policies of its attribute. ``args`` are the message,
    the full name of the attribute and the names of the policies, in the
    order of its group; create it with :meth:`for_policies`.
    """

    args: tuple[str, str, tuple[str, ...]]

    @classmethod
    def for_policies(cls, attr: str, policies: tuple[str, ...]) -> t.Self:
        names = ", ".join(policies)
        return cls(f"{attr}: the value breaks the policies {names}", attr, policies)

    @property
    def attr(self) -> str:
        return self.args[1]

    @property
    def policies(self) -> tuple[str, ...]:
        return self.args[2]

    @t.override
    def __str__(self) -> str:
        return self.args[0]
