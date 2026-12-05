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

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    # the kinds of a value alone, plain data of no other part of the auth
    from ingot_auth.attrs.data import AuthAttrValue


class AuthProfilesStorage(Unit):
    """
    The storage of the profiles: the profiles themselves and the values of
    their attributes, what a backend implements, and as slots their
    identities, their secrets and their PINs, each abstract.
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
    async def get_attr_values(
        self, uid: str, kinds: "Mapping[str, type]"
    ) -> "dict[str, AuthAttrValue]":
        """
        The values of the attributes of a profile, of those of ``kinds``, the
        kind of each by its name, which a backend storing them otherwise gives
        them back as; none of a profile of none, nor of one not set.
        """
        return await self._get_attr_values(uid, kinds)

    @t.final
    async def set_attr_value(
        self, uid: str, name: str, value: "AuthAttrValue | None"
    ) -> None:
        """
        Sets the value of an attribute of a profile, by its name, its full
        name; ``None`` unsets it.

        :raises AuthProfileNotFoundError: no profile has the uid.
        """
        check_owner(uid)
        await self._set_attr_value(uid, name, value)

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

    @abc.abstractmethod
    async def _get_attr_values(
        self, uid: str, kinds: "Mapping[str, type]"
    ) -> "dict[str, AuthAttrValue]":
        raise NotImplementedError(f"{type(self).__qualname__}._get_attr_values")

    @abc.abstractmethod
    async def _set_attr_value(
        self, uid: str, name: str, value: "AuthAttrValue | None"
    ) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._set_attr_value")
