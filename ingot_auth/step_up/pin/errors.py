"""The errors of the PIN."""

__all__ = ("AuthPinInvalidError",)

import typing as t

from ingots.puer import UserError


class AuthPinInvalidError(UserError):
    """
    A new PIN breaks policies of the PIN, digits alone, of a length: the
    policies broken named, in the order of their group, the PIN never.
    ``args`` are the message, then the policies.
    """

    args: tuple[str, tuple[str, ...]]

    @classmethod
    def for_policies(cls, policies: tuple[str, ...]) -> t.Self:
        names = ", ".join(map(repr, policies))
        return cls(f"the PIN breaks the policies {names}", policies)

    @property
    def policies(self) -> tuple[str, ...]:
        return self.args[1]

    @t.override
    def __str__(self) -> str:
        return str(self.args[0])
