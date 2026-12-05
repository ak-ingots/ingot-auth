"""The storage of the profiles."""

__all__ = (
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
    "AuthProfilesStorage",
    "AuthSecretChangedError",
    "AuthSecretNotFoundError",
    "BaseAuthIdentitiesStorage",
    "BaseAuthPinsStorage",
    "BaseAuthSecretsStorage",
)

import abc
import typing as t

from ingots.puer import Slot, Unit

from ..owners import check_owner
from .data import (
    AuthIdentity,
    AuthPin,
    AuthProfile,
    AuthProfileSecrets,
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


class AuthProfilesStorage(Unit):
    """
    The storage of the profiles: the profiles themselves, what a backend
    implements, and as slots their identities, their secrets and their
    PINs, each abstract.
    """

    identities = Slot(BaseAuthIdentitiesStorage)  # type: ignore[type-abstract]
    secrets = Slot(BaseAuthSecretsStorage)  # type: ignore[type-abstract]
    pins = Slot(BaseAuthPinsStorage)  # type: ignore[type-abstract]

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
