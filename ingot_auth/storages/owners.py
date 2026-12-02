"""
The owner of the transaction of the current context (ADR 0021): the uid of
the profile whose data it writes, or ``None``, of the global data; so that a
storage of the data of an owner refuses the write of another, as the row
level security of SQL would, and a backend may one day pick the database of
the owner by it.
"""

__all__ = ("check_owner", "get_owner", "set_owner")

import contextvars

from .errors import AuthTransactionError

# the owner of the open transaction, unset out of one
_owner: "contextvars.ContextVar[tuple[str | None] | None]" = contextvars.ContextVar(
    "ingot_auth_owner", default=None
)


def get_owner() -> tuple[str | None] | None:
    """The owner of the open transaction, a tuple of it; ``None`` out of one."""
    return _owner.get()


def set_owner(owner: tuple[str | None] | None) -> None:
    """Internal: what :class:`AuthStorage` begins and ends."""
    _owner.set(owner)


def check_owner(uid: str) -> None:
    """
    Checks a write of the data of the profile ``uid`` in the open transaction,
    if one is: of its owner alone; out of one, anything.

    :raises AuthTransactionError: the transaction is of another owner, or of
        the global data.
    """
    if (owner := _owner.get()) is not None and owner[0] != uid:
        raise AuthTransactionError.for_owner(owner[0], uid)
