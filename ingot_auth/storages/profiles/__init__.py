"""The storage of the profiles."""

__all__ = (
    "AuthAttr",
    "AuthIdentity",
    "AuthIdentityConflictError",
    "AuthIdentityError",
    "AuthIdentityNotFoundError",
    "AuthPin",
    "AuthPinNotFoundError",
    "AuthProfile",
    "AuthProfileConflictError",
    "AuthProfileError",
    "AuthProfileNotFoundError",
    "AuthProfileSecrets",
    "AuthProfileValues",
    "AuthProfilesStorage",
    "AuthSecretChangedError",
    "AuthSecretNotFoundError",
    "AuthTag",
    "BaseAuthAttrsStorage",
    "BaseAuthIdentitiesStorage",
    "BaseAuthPinsStorage",
    "BaseAuthProfileValuesStorage",
    "BaseAuthSecretsStorage",
    "BaseAuthTagsStorage",
)

import abc
import typing as t

from ingots.puer import Slot, Unit

from ..owners import check_owner
from .attrs import BaseAuthAttrsStorage
from .data import (
    AuthAttr,
    AuthIdentity,
    AuthPin,
    AuthProfile,
    AuthProfileSecrets,
    AuthProfileValues,
    AuthTag,
)
from .errors import (
    AuthIdentityConflictError,
    AuthIdentityError,
    AuthIdentityNotFoundError,
    AuthPinNotFoundError,
    AuthProfileConflictError,
    AuthProfileError,
    AuthProfileNotFoundError,
    AuthSecretChangedError,
    AuthSecretNotFoundError,
)
from .identities import BaseAuthIdentitiesStorage
from .pins import BaseAuthPinsStorage
from .secrets import BaseAuthSecretsStorage
from .tags import BaseAuthTagsStorage
from .values import BaseAuthProfileValuesStorage


class AuthProfilesStorage(Unit):
    """
    The storage of the profiles: the profiles themselves, what a backend
    implements, and as slots the registries, the identities of the profiles,
    the secrets of these, their PINs and their values, each abstract.
    """

    tags = Slot(BaseAuthTagsStorage)  # type: ignore[type-abstract]
    attrs = Slot(BaseAuthAttrsStorage)  # type: ignore[type-abstract]
    identities = Slot(BaseAuthIdentitiesStorage)  # type: ignore[type-abstract]
    secrets = Slot(BaseAuthSecretsStorage)  # type: ignore[type-abstract]
    pins = Slot(BaseAuthPinsStorage)  # type: ignore[type-abstract]
    values = Slot(BaseAuthProfileValuesStorage)  # type: ignore[type-abstract]

    @t.final
    async def create(self, profile: AuthProfile) -> None:
        """
        Stores a new profile.

        :raises AuthProfileConflictError: its uid is taken.
        """
        check_owner(profile.uid)
        await self._create(profile)

    @t.final
    async def get(self, uid: str) -> AuthProfile:
        """
        The profile of a uid.

        :raises AuthProfileNotFoundError: no profile has it.
        """
        return await self._get(uid)

    @t.final
    async def get_secrets(self, uid: str) -> AuthProfileSecrets:
        """
        The secrets of a profile at once, those of :attr:`secrets` and of
        :attr:`pins`; of a profile of none, none.
        """
        return await self._get_secrets(uid)

    async def _get_secrets(self, uid: str) -> AuthProfileSecrets:
        """
        Of its storages, a read each; a backend keeping them together reads
        them once.
        """
        try:
            password: str | None = await self.secrets.get(uid)
        except AuthSecretNotFoundError:
            password = None
        try:
            pin: AuthPin | None = await self.pins.get(uid)
        except AuthPinNotFoundError:
            pin = None
        return AuthProfileSecrets(password=password, pin=pin)

    @abc.abstractmethod
    async def _create(self, profile: AuthProfile) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._create")

    @abc.abstractmethod
    async def _get(self, uid: str) -> AuthProfile:
        raise NotImplementedError(f"{type(self).__qualname__}._get")
