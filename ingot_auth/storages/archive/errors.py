"""The errors of an archive."""

__all__ = ("AuthSliceNotFoundError",)

import typing as t

from ingots.puer import UserError


class AuthSliceNotFoundError(UserError):
    """No slice has the uid. ``args`` are the message and the uid."""

    args: tuple[str, str]

    @classmethod
    def for_uid(cls, uid: str) -> t.Self:
        return cls(f"no slice {uid!r}", uid)

    @property
    def uid(self) -> str:
        return self.args[1]

    @t.override
    def __str__(self) -> str:
        return str(self.args[0])
