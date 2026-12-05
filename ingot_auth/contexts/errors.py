"""The errors of the contexts."""

__all__ = ("AuthContextInvalidError",)

import typing as t

from ingots.puer import UserError


class AuthContextInvalidError(UserError):
    """
    The values of a request refused by the context of their place, every
    attribute refused named with why. ``args`` are the message, the place,
    the full name of the context, and the refusals, ``device: missing``;
    create it with :meth:`for_refused`.
    """

    args: tuple[str, str, tuple[str, ...]]

    @classmethod
    def for_refused(cls, place: str, refused: tuple[str, ...]) -> t.Self:
        return cls(f"{place}: {'; '.join(refused)}", place, refused)

    @property
    def place(self) -> str:
        return self.args[1]

    @property
    def refused(self) -> tuple[str, ...]:
        return self.args[2]

    @t.override
    def __str__(self) -> str:
        return self.args[0]
