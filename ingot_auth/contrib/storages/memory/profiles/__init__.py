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

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrValue


class AuthMemoryProfilesStorage(AuthMemoryStateMixin, AuthProfilesStorage):
    """The storage of the profiles in memory."""

    identities = Slot(AuthMemoryIdentitiesStorage)
    secrets = Slot(AuthMemorySecretsStorage)
    pins = Slot(AuthMemoryPinsStorage)

    def __init__(self) -> None:
        super().__init__()
        self._profiles: dict[str, AuthProfile] = {}
        self._attr_values: dict[str, dict[str, AuthAttrValue]] = {}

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

    @t.override
    async def _get_attr_values(
        self, uid: str, kinds: "Mapping[str, type]"
    ) -> "dict[str, AuthAttrValue]":
        values = self._attr_values.get(uid, {})
        return {name: values[name] for name in kinds if name in values}

    @t.override
    async def _set_attr_value(
        self, uid: str, name: str, value: "AuthAttrValue | None"
    ) -> None:
        if uid not in self._profiles:
            raise AuthProfileNotFoundError.for_uid(uid)
        values = self._attr_values.setdefault(uid, {})
        if value is None:
            values.pop(name, None)
        else:
            values[name] = value
