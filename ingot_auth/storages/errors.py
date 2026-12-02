"""The errors of the storages: of the transactions, and of the registries."""

__all__ = (
    "AuthItemConflictError",
    "AuthItemNotFoundError",
    "AuthRegistryError",
    "AuthTransactionError",
)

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


class AuthRegistryError(UserError):
    """
    An error of a registry. ``args`` are the message, the registry and the
    id or the name in question, so the error survives pickling; create it
    with the class methods of its subclasses.
    """

    args: tuple[str, str, int | str]

    @property
    def registry(self) -> str:
        """The registry: ``profiles.tags``, ``sessions.attrs``."""
        return self.args[1]

    @property
    def key(self) -> int | str:
        """The id or the name in question."""
        return self.args[2]

    @t.override
    def __str__(self) -> str:
        return self.args[0]


class AuthItemConflictError(AuthRegistryError):
    """An id or a name is taken."""

    @classmethod
    def for_uid(cls, registry: str, item_uid: int) -> t.Self:
        """The id is taken, or was."""
        return cls(
            f"{registry}: the id {item_uid} is not available", registry, item_uid
        )

    @classmethod
    def for_name(cls, registry: str, name: str) -> t.Self:
        """The name is taken."""
        return cls(f"{registry}: the name {name!r} is not available", registry, name)


class AuthItemNotFoundError(AuthRegistryError):
    """No item has the id, or an item is not bound to another."""

    @classmethod
    def for_uid(cls, registry: str, item_uid: int) -> t.Self:
        """No item has ``item_uid``."""
        return cls(f"{registry}: no item {item_uid}", registry, item_uid)

    @classmethod
    def for_binding(cls, registry: str, item_uid: int, bound_uid: int) -> t.Self:
        """The item ``item_uid`` is not bound to ``bound_uid``; the key is both."""
        key = f"{item_uid}:{bound_uid}"
        return cls(f"{registry}: no binding {key}", registry, key)
