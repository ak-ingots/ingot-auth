"""
The operations of the PIN: its setup by its user, proved by
``auth.step_up.setup``, its change and its deletion by the PIN itself, and
its reset by an operator.
"""

__all__ = (
    "AuthChangeOwnPinOperation",
    "AuthChangeOwnPinParameters",
    "AuthDeleteOwnPinOperation",
    "AuthDeleteOwnPinParameters",
    "AuthProvedSetOwnPinOperation",
    "AuthProvedSetOwnPinParameters",
    "AuthResetPinOperation",
    "AuthResetPinParameters",
    "AuthSetOwnPinOperation",
    "AuthSetOwnPinParameters",
)

import typing as t
from dataclasses import dataclass, field

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions

from ingot_auth.caches import AuthCaller
from ingot_auth.storages import AuthProfileNotFoundError

from ..data import AuthProof
from ..operations import BaseAuthProvedOperation

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject

    from ..guards import BaseAuthProofGuard
    from . import AuthPinUnit


def _get_profile_uid(metadata: OperationMetadata) -> str:
    """The profile of the caller: a PIN is of a signed-in user."""
    caller = metadata.caller
    if not isinstance(caller, AuthCaller):
        raise AuthProfileNotFoundError.for_uid(caller.uid)
    return caller.uid


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSetOwnPinParameters:
    """The PIN to set: not in its ``repr``."""

    pin: str = field(repr=False)


class AuthSetOwnPinOperation(BaseOperation[AuthSetOwnPinParameters, None]):
    """
    Sets the PIN of the caller, in place of one, locked or not, checked by
    ``policies_set``; recorded, the callers of the profile forgotten, as its
    profile tells it set up. Its wrapper proves it.

    :raises AuthPinInvalidError: it breaks policies.
    :raises AuthProfileNotFoundError: the caller has no profile.
    """

    parent: "AuthPinUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_MANAGE_OWN)

    @t.override
    async def _run(
        self, parameters: AuthSetOwnPinParameters, metadata: OperationMetadata
    ) -> None:
        uid = _get_profile_uid(metadata)
        await self.parent._set(uid, parameters.pin, metadata)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthProvedSetOwnPinParameters(AuthSetOwnPinParameters):
    """The setup of a kind, a protected operation: its proof, if any."""

    proof: AuthProof | None = field(default=None, repr=False)


class AuthProvedSetOwnPinOperation(
    BaseAuthProvedOperation[AuthProvedSetOwnPinParameters, None]
):
    """The setup of the PIN, proved by ``auth.step_up.setup``."""

    project: "AuthProject"

    @t.override
    def _get_wrapped_cls(self) -> type[AuthSetOwnPinOperation]:
        return AuthSetOwnPinOperation

    @t.override
    def _get_proof_guard(self) -> "BaseAuthProofGuard":
        return self.project.auth.step_up.setup


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthChangeOwnPinParameters:
    """The old PIN and the new one: neither in its ``repr``."""

    old: str = field(repr=False)
    new: str = field(repr=False)


class AuthChangeOwnPinOperation(BaseOperation[AuthChangeOwnPinParameters, None]):
    """
    Changes the PIN of the caller, proved by the old one itself, as a
    password by the old one: a wrong one counted as a failure; recorded.

    :raises AuthProofRefusedError: the old PIN is wrong.
    :raises AuthProofLockedError: it is locked.
    :raises AuthProofNotConfiguredError: the caller has none.
    :raises AuthPinInvalidError: the new one breaks policies.
    """

    parent: "AuthPinUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_MANAGE_OWN)

    @t.override
    async def _run(
        self, parameters: AuthChangeOwnPinParameters, metadata: OperationMetadata
    ) -> None:
        uid = _get_profile_uid(metadata)
        await self.parent._check(uid, parameters.old)
        await self.parent._set(uid, parameters.new, metadata)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthDeleteOwnPinParameters:
    """The PIN, the proof of its own deletion: not in its ``repr``."""

    pin: str = field(repr=False)


class AuthDeleteOwnPinOperation(BaseOperation[AuthDeleteOwnPinParameters, None]):
    """
    Deletes the PIN of the caller, proved by it; recorded, the callers of
    the profile forgotten, as its profile tells it set up no more.

    :raises AuthProofRefusedError: the PIN is wrong.
    :raises AuthProofLockedError: it is locked.
    :raises AuthProofNotConfiguredError: the caller has none.
    """

    project: "AuthProject"
    parent: "AuthPinUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_MANAGE_OWN)

    @t.override
    async def _run(
        self, parameters: AuthDeleteOwnPinParameters, metadata: OperationMetadata
    ) -> None:
        uid = _get_profile_uid(metadata)
        await self.parent._check(uid, parameters.pin)
        await self.parent._drop(uid, metadata)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthResetPinParameters:
    profile_uid: str


class AuthResetPinOperation(BaseOperation[AuthResetPinParameters, None]):
    """
    Resets the PIN of a profile, by an operator: dropped, never set by it,
    so that its user sets a new one; recorded, the callers forgotten. A
    profile of no PIN, nothing more.

    :raises AuthProfileNotFoundError: no profile has the uid.
    """

    project: "AuthProject"
    parent: "AuthPinUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_RESET)

    @t.override
    async def _run(
        self, parameters: AuthResetPinParameters, metadata: OperationMetadata
    ) -> None:
        await self.project.auth.storage.profiles.get(parameters.profile_uid)
        await self.parent._drop(parameters.profile_uid, metadata)
