"""The storage of the profiles in memory."""

__all__ = (
    "AuthMemoryIdentitiesStorage",
    "AuthMemoryProfilesStorage",
    "AuthMemoryPinsStorage",
    "AuthMemorySecretsStorage",
)

import typing as t

from ingots.puer import Slot

from ingot_auth.storages import (
    AuthProfile,
    AuthProfileConflictError,
    AuthProfileNotFoundError,
    AuthProfilesStorage,
)

from ..state import AuthMemoryStateMixin
from .identities import AuthMemoryIdentitiesStorage
from .pins import AuthMemoryPinsStorage
from .secrets import AuthMemorySecretsStorage


class AuthMemoryProfilesStorage(AuthMemoryStateMixin, AuthProfilesStorage):
    """The storage of the profiles in memory."""

    identities = Slot(AuthMemoryIdentitiesStorage)
    secrets = Slot(AuthMemorySecretsStorage)
    pins = Slot(AuthMemoryPinsStorage)

    def __init__(self) -> None:
        super().__init__()
        self._profiles: dict[str, AuthProfile] = {}

    @t.override
    async def _create(self, profile: AuthProfile) -> None:
        if profile.uid in self._profiles:
            raise AuthProfileConflictError.for_uid(profile.uid)
        self._profiles[profile.uid] = profile

    @t.override
    async def _get(self, uid: str) -> AuthProfile:
        try:
            return self._profiles[uid]
        except KeyError:
            raise AuthProfileNotFoundError.for_uid(uid) from None
