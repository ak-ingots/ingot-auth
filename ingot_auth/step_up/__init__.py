"""
The step-up, as RFC 9470 names it: the assurance of a signed-in user raised
for one call of a protected operation by a proof given with it. Not identity
proofing, nor a proof of work.

A protected operation is a wrapper, :class:`BaseAuthProvedOperation`, of an
operation as it is. The project sets how its calls are proved in one
place, a subclass of :class:`AuthStepUpUnit`: the guard in the slot
``default``, and the kinds of a proof, its slots of verifiers, adapters of
the units where the secrets live, in the order of preference::

    class AppStepUpUnit(AuthStepUpUnit):
        default = Slot(AuthEveryCallGuard)
        pin = Slot(AppPinVerifier)
"""

__all__ = (
    "AuthEveryCallGuard",
    "AuthOpenGuard",
    "AuthProof",
    "AuthProofLockedError",
    "AuthProofNotConfiguredError",
    "AuthProofRefusedError",
    "AuthProofRequiredError",
    "AuthProofState",
    "AuthPasswordProof",
    "AuthPasswordVerifier",
    "AuthProvedParameters",
    "AuthSignInGuard",
    "AuthSignInRequiredError",
    "AuthStepUpUnit",
    "BaseAuthProofGuard",
    "BaseAuthProofVerifier",
    "BaseAuthProvedOperation",
)

import types
import typing as t

from ingots.defaults.operations import Permissions
from ingots.puer import Slot, Unit

from .data import AuthProof, AuthProofState
from .errors import (
    AuthProofLockedError,
    AuthProofNotConfiguredError,
    AuthProofRefusedError,
    AuthProofRequiredError,
    AuthSignInRequiredError,
)
from .guards import (
    AuthEveryCallGuard,
    AuthOpenGuard,
    AuthSignInGuard,
    BaseAuthProofGuard,
)
from .operations import AuthProvedParameters, BaseAuthProvedOperation
from .verifiers import AuthPasswordProof, AuthPasswordVerifier, BaseAuthProofVerifier

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.project import AuthProject


class AuthStepUpUnit(Unit):
    """
    ``auth.step_up``, the container of the feature: the guard of the
    project, :attr:`default`, nothing asked by default, its exceptions
    beside it in slots of their own, :attr:`setup` that of the setup of a
    kind; and the kinds of the project, its slots
    of verifiers, the password by default, by the types of their proofs,
    :meth:`get_verifiers`, which the metadata tells a client.
    """

    project: "AuthProject"
    default: Slot[BaseAuthProofGuard] = Slot(AuthOpenGuard)
    setup: Slot[BaseAuthProofGuard] = Slot(AuthSignInGuard)
    password = Slot(AuthPasswordVerifier)

    _verifiers: "Mapping[type[AuthProof], BaseAuthProofVerifier[t.Any]]"

    @t.final
    def get_verifiers(self) -> "Mapping[type[AuthProof], BaseAuthProofVerifier[t.Any]]":
        """
        The kinds of the project by the types of their proofs, its slots of
        verifiers in their order, whatever the guard of the project: an
        operation may be proved by another guard.
        """
        try:
            return self._verifiers
        except AttributeError:
            pass
        self._verifiers = self._build_verifiers()
        return self._verifiers

    @t.final
    async def get_states(
        self, profile_uid: str
    ) -> "dict[type[AuthProof], AuthProofState]":
        """
        The kinds a profile has set up, in their order, each with its state:
        what its client sees of its profile, its secrets read once.
        """
        secrets = await self.project.auth.storage.profiles.get_secrets(profile_uid)
        states: dict[type[AuthProof], AuthProofState] = {}
        for kind, verifier in self.get_verifiers().items():
            if (state := await verifier.get_state(profile_uid, secrets)) is not None:
                states[kind] = state
        return states

    @t.final
    def get_signed_in_permissions(self) -> Permissions:
        """What the kinds of the project give a signed-in user."""
        permissions = Permissions()
        for verifier in self.get_verifiers().values():
            permissions |= verifier.get_signed_in_permissions()
        return permissions

    @t.final
    def get_verifier[ProofType: AuthProof](
        self, kind: type[ProofType]
    ) -> "BaseAuthProofVerifier[ProofType] | None":
        """The verifier of a kind, of the exact type; ``None`` for none."""
        verifier: BaseAuthProofVerifier[ProofType] | None = self.get_verifiers().get(
            kind
        )
        return verifier

    @t.final
    def _build_verifiers(
        self,
    ) -> "Mapping[type[AuthProof], BaseAuthProofVerifier[t.Any]]":
        kind = BaseAuthProofVerifier
        verifiers = (
            self.slots_find_entity(name, kind)  # type: ignore[type-abstract]
            for name, _ in type(self).slots_iter(kind)  # type: ignore[type-abstract]
        )
        return types.MappingProxyType(
            {verifier.get_proof_type(): verifier for verifier in verifiers}
        )
