"""
The PIN, a kind of a proof born of the step-up, with no other owner: its
unit is its verifier too, no adapter. A project takes it in a slot of its
step-up, the core declaring none::

    class AppStepUpUnit(AuthStepUpUnit):
        default = Slot(AuthEveryCallGuard)
        pin = Slot(AuthPinUnit)

Not a factor of a sign-in: of the same category as the password,
knowledge, it signs no one in and counts for no MFA.
"""

__all__ = (
    "AuthChangeOwnPinOperation",
    "AuthChangeOwnPinParameters",
    "AuthDeleteOwnPinOperation",
    "AuthDeleteOwnPinParameters",
    "AuthPinDigitsPolicy",
    "AuthPinInvalidError",
    "AuthPinLengthPolicy",
    "AuthPinProof",
    "AuthPinSetParameters",
    "AuthPinSetPolicies",
    "AuthPinUnit",
    "AuthProvedSetOwnPinOperation",
    "AuthProvedSetOwnPinParameters",
    "AuthResetPinOperation",
    "AuthResetPinParameters",
    "AuthSetOwnPinOperation",
    "AuthSetOwnPinParameters",
)

import asyncio
import typing as t

from ingots.defaults.operations import (
    OperationMetadata,
    OperationsOwner,
    PermissionFlags,
    Permissions,
    PermissionsSlot,
)
from ingots.puer import Factory, Slot, Unit

from ingot_auth.methods.password import AuthScryptPasswordHasher
from ingot_auth.policies import (
    AuthLengthConfig,
    AuthLengthPolicy,
    AuthPolicyViolationError,
    get_violated_policies,
)
from ingot_auth.storages import (
    AuthActivityAction,
    AuthPinNotFoundError,
    AuthProfileSecrets,
)

from ..data import AuthProofState
from ..errors import (
    AuthProofLockedError,
    AuthProofNotConfiguredError,
    AuthProofRefusedError,
)
from ..verifiers import BaseAuthProofVerifier
from .data import AuthPinProof
from .errors import AuthPinInvalidError
from .operations import (
    AuthChangeOwnPinOperation,
    AuthChangeOwnPinParameters,
    AuthDeleteOwnPinOperation,
    AuthDeleteOwnPinParameters,
    AuthProvedSetOwnPinOperation,
    AuthProvedSetOwnPinParameters,
    AuthResetPinOperation,
    AuthResetPinParameters,
    AuthSetOwnPinOperation,
    AuthSetOwnPinParameters,
)
from .policies import (
    AuthPinDigitsPolicy,
    AuthPinLengthPolicy,
    AuthPinSetParameters,
    AuthPinSetPolicies,
)

if t.TYPE_CHECKING:
    from ingots.defaults.operations import Caller

    from ingot_auth.project import AuthProject


class AuthPinUnit(BaseAuthProofVerifier[AuthPinProof], OperationsOwner, Unit):
    """
    ``auth.step_up.pin``: the PIN of a profile, digits alone, checked by
    :attr:`policies_set`, hashed by the hasher of its slot ``hasher``, one of
    the password, salted and costly, as ten thousand PINs of four digits are
    tried in no time once a hash leaks; kept by the storage of the profiles,
    ``pins``, with the count of its failures, which locks it over
    ``AUTH_STEP_UP_PIN_MAX_FAILURES``, whatever the session or the process.
    A hasher replaced in the slot verifies the hashes of the old no more:
    their users set their PINs again.
    """

    class Flags(PermissionFlags):
        """
        The flags of the domain of the PIN, ``auth.step_up.pin``: each kept for
        good. ``auth.grp_signed_in`` grants the management of the own PIN.
        """

        CAN_MANAGE_OWN = 1 << 0
        CAN_RESET = 1 << 1

    project: "AuthProject"
    permissions = PermissionsSlot(Flags)
    hasher = Slot(AuthScryptPasswordHasher)
    policies_set = AuthPinSetPolicies(AuthPinDigitsPolicy, AuthPinLengthPolicy)

    op_set_own = Factory(AuthProvedSetOwnPinOperation)
    op_change_own = Factory(AuthChangeOwnPinOperation)
    op_delete_own = Factory(AuthDeleteOwnPinOperation)
    op_reset = Factory(AuthResetPinOperation)

    @t.override
    def get_signed_in_permissions(self) -> Permissions:
        return self.permissions(self.Flags.CAN_MANAGE_OWN)

    @t.final
    @t.override
    def get_proof_type(self) -> type[AuthPinProof]:
        return AuthPinProof

    @t.final
    @t.override
    async def is_configured(self, profile_uid: str) -> bool:
        try:
            await self.project.auth.storage.profiles.pins.get(profile_uid)
        except AuthPinNotFoundError:
            return False
        return True

    @t.final
    @t.override
    async def get_state(
        self, profile_uid: str, secrets: AuthProfileSecrets
    ) -> AuthProofState | None:
        if (kept := secrets.pin) is None:
            return None
        if kept.failures >= self.project.settings.configs.AUTH_STEP_UP_PIN_MAX_FAILURES:
            return AuthProofState.LOCKED
        return AuthProofState.SET

    @t.final
    def get_lengths(self) -> AuthLengthConfig | None:
        """
        The lengths of a PIN its group of policies takes, of its first policy
        of a length, which the metadata tells; none, a group of none.
        """
        for cls in self.policies_set.classes:
            if issubclass(cls, AuthLengthPolicy):
                return cls.CONFIG
        return None

    @t.final
    @t.override
    async def verify(self, caller: "Caller", proof: AuthPinProof) -> None:
        await self._check(caller.uid, proof.pin)

    @t.final
    async def _check(self, uid: str, pin: str) -> None:
        """
        Checks the PIN of a profile: each counted as a failure before it is
        checked, a right one resetting the count.

        :raises AuthProofNotConfiguredError: it has none.
        :raises AuthProofLockedError: locked, right or not, or those being
            checked reach the limit already.
        :raises AuthProofRefusedError: wrong.
        """
        try:
            # a client that leaves does not cut it: its right PIN would stay
            # counted as a failure
            is_right = await asyncio.shield(self._try(uid, pin))
        except AuthPinNotFoundError:
            raise AuthProofNotConfiguredError.for_kind(AuthPinProof) from None
        if is_right is None:
            raise AuthProofLockedError.for_kind(AuthPinProof)
        if not is_right:
            raise AuthProofRefusedError.for_kind(AuthPinProof)

    @t.final
    async def _try(self, uid: str, pin: str) -> bool | None:
        """Whether the PIN of a profile is right; ``None``, locked, not checked."""
        pins = self.project.auth.storage.profiles.pins
        limit = self.project.settings.configs.AUTH_STEP_UP_PIN_MAX_FAILURES
        kept = await pins.get(uid)
        if kept.failures >= limit:
            return None
        # before the hash, which takes long: tries sent at once would all read
        # a count below the limit
        failures = await pins.add_failure(uid)
        if failures > limit:
            return None
        is_right = await asyncio.to_thread(self.hasher.verify, pin, kept.secret)
        if is_right:
            now = await pins.get(uid)
            if now.secret != kept.secret:
                return False  # changed meanwhile: the count is of the new one
            failures = now.failures
            await pins.reset_failures(uid)
        if failures >= limit:
            # locked now, or no more: the profile tells it, its hash changes
            await self.project.auth.sessions.forget_callers(uid)
        return is_right

    @t.final
    async def _set(self, uid: str, pin: str, metadata: OperationMetadata) -> None:
        """
        Sets the PIN of a profile, checked by :attr:`policies_set`, in place
        of one, its failures none.

        :raises AuthPinInvalidError: it breaks policies.
        """
        try:
            await self.project.operations.run_all_in_group(
                self.policies_set, AuthPinSetParameters(value=pin), metadata
            )
        except* AuthPolicyViolationError as violations:
            names = get_violated_policies(violations)
            raise AuthPinInvalidError.for_policies(names) from violations
        secret = await asyncio.to_thread(self.hasher.hash, pin)
        auth = self.project.auth
        async for transaction in auth.sessions.change_callers(uid):
            async with transaction:
                action = AuthActivityAction.CREATE
                if await self.is_configured(uid):
                    action = AuthActivityAction.UPDATE
                await auth.storage.profiles.pins.put(uid, secret)
                await auth.activities.record(self, uid, action, metadata)

    @t.final
    async def _drop(self, uid: str, metadata: OperationMetadata) -> None:
        """Drops the PIN of a profile, recorded, its callers forgotten."""
        auth = self.project.auth
        async for transaction in auth.sessions.change_callers(uid):
            async with transaction:
                await auth.storage.profiles.pins.delete(uid)
                await auth.activities.record(
                    self, uid, AuthActivityAction.DELETE, metadata
                )
