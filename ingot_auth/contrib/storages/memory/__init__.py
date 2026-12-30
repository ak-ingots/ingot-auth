"""
The storage in memory: for the tests and the addon run on its own. What it
stores is gone with the project. An application declares it in the slot of
its auth: ``storage = Slot(AuthMemoryStorage)``.
"""

__all__ = (
    "AuthMemoryAccessStorage",
    "AuthMemoryActivitiesStorage",
    "AuthMemoryClosedSessionsStorage",
    "AuthMemoryIdentitiesStorage",
    "AuthMemoryMembersStorage",
    "AuthMemoryProfilesStorage",
    "AuthMemoryPinsStorage",
    "AuthMemorySecretsStorage",
    "AuthMemorySessionsStorage",
    "AuthMemorySignUpRecordsStorage",
    "AuthMemorySignUpStorage",
    "AuthMemoryStateMixin",
    "AuthMemoryStorage",
)

import typing as t

from ingots.puer import Slot

from ingot_auth.storages import AuthStorage

from .access import AuthMemoryAccessStorage, AuthMemoryMembersStorage
from .activities import AuthMemoryActivitiesStorage
from .profiles import (
    AuthMemoryIdentitiesStorage,
    AuthMemoryPinsStorage,
    AuthMemoryProfilesStorage,
    AuthMemorySecretsStorage,
)
from .sessions import (
    AuthMemoryClosedSessionsStorage,
    AuthMemorySessionsStorage,
)
from .sign_up import AuthMemorySignUpRecordsStorage, AuthMemorySignUpStorage
from .state import AuthMemoryStateMixin

if t.TYPE_CHECKING:
    from collections.abc import Iterator


class AuthMemoryTakenError(Exception):
    """Internal: another transaction has the profile."""


class AuthMemoryStorage(AuthStorage):
    """
    The storage of the auth in memory. A transaction copies every storage
    when it begins and puts the copies back when it is rolled back: it
    isolates nothing, so a rollback undoes what other tasks wrote meanwhile
    too, but those of the same owner, which wait for it. For the tests and a
    project of one task at a time.
    """

    LOCK_DELAYS = (0.05, 0.15, 0.4)

    profiles = Slot(AuthMemoryProfilesStorage)
    sessions = Slot(AuthMemorySessionsStorage)
    sign_up = Slot(AuthMemorySignUpStorage)
    access = Slot(AuthMemoryAccessStorage)
    activities = Slot(AuthMemoryActivitiesStorage)

    def __init__(self) -> None:
        super().__init__()
        self._taken: set[str] = set()

    @t.override
    async def _begin(self, owner: str | None) -> object:
        if owner in self._taken:
            raise AuthMemoryTakenError(owner)
        states = {path: entity._memory_save() for path, entity in self._iter_states()}
        if owner is not None:
            self._taken.add(owner)
        return owner, states

    @t.override
    async def _commit(self, transaction: object) -> None:
        owner, _ = t.cast("tuple[str, object]", transaction)
        self._taken.discard(owner)

    @t.override
    async def _rollback(self, transaction: object) -> None:
        owner, states = t.cast("tuple[str, dict[str, dict[str, object]]]", transaction)
        self._taken.discard(owner)
        for path, entity in self._iter_states():
            entity._memory_restore(states[path])

    @t.override
    def _is_conflict(self, error: BaseException) -> bool:
        return isinstance(error, AuthMemoryTakenError)

    def _iter_states(self) -> "Iterator[tuple[str, AuthMemoryStateMixin]]":
        """Every storage of the backend, created on the way, with its path."""
        for path, slot in type(self).slots_walk():
            if issubclass(slot.cls, AuthMemoryStateMixin):
                entity = self.slots_find_entity(path)
                yield path, t.cast(AuthMemoryStateMixin, entity)
