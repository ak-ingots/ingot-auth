"""The errors of the storages: of the transactions."""

__all__ = ("AuthTransactionError", "AuthWriteConflictError")

import typing as t

from ingots.puer import UserError


class AuthTransactionError(Exception):
    """
    A transaction is begun, committed or rolled back out of turn: a call of
    the storage is wrong, not the data. ``args`` are the message.
    """

    @classmethod
    def for_begun(cls) -> t.Self:
        return cls("a transaction is begun already")

    @classmethod
    def for_not_begun(cls) -> t.Self:
        return cls("no transaction is begun")

    @classmethod
    def for_owner(cls, owner: str | None, uid: str) -> t.Self:
        # the uids, a profile's, tell no secret, so that a log of it tells whose
        return cls(f"a transaction of {owner or 'the global data'!r} writes {uid!r}")

    @t.override
    def __str__(self) -> str:
        return str(self.args[0])


class AuthWriteConflictError(UserError):
    """
    Another transaction has the profile this one takes, or a write out of any
    met one of it: nothing of it is kept, and the caller may try again.
    ``args`` are the message.
    """

    @classmethod
    def create(cls) -> t.Self:
        return cls("another request changes the same, try again")

    @t.override
    def __str__(self) -> str:
        return str(self.args[0])
