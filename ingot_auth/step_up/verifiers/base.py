"""
The verifier of a kind of a proof: an adapter in a slot of ``auth.step_up``
of the unit where the secret of the kind lives, the password of the
methods, a factor, which knows nothing of the step-up.
"""

__all__ = ("BaseAuthProofVerifier",)

import abc
import typing as t

from ingots.defaults.operations import Permissions
from ingots.puer import Entity

from ..data import AuthProof, AuthProofState

if t.TYPE_CHECKING:
    from ingots.defaults.operations import Caller

    from ingot_auth.project import AuthProject
    from ingot_auth.storages import AuthProfileSecrets


class BaseAuthProofVerifier[ProofType: AuthProof](Entity):
    """
    A kind of a proof: what a client gives, :meth:`get_proof_type`, whether
    a caller has it set up, and its check. ``auth.step_up`` takes its slots
    of verifiers for the kinds of the project, in their order.
    """

    project: "AuthProject"

    def get_signed_in_permissions(self) -> Permissions:
        """
        What the kind gives a signed-in user, as ``auth.grp_signed_in``
        grants it: the management of its own secret, for a kind of its own;
        none here, an adapter of a unit that grants its own.
        """
        return Permissions()

    @abc.abstractmethod
    def get_proof_type(self) -> type[ProofType]:
        """The dataclass a client gives, the kind itself."""
        raise NotImplementedError

    @abc.abstractmethod
    async def is_configured(self, profile_uid: str) -> bool:
        """
        Whether a profile has set the kind up: what its client sees of it, so
        that a change of it forgets the callers of the profile.
        """
        raise NotImplementedError

    async def get_state(
        self, profile_uid: str, secrets: "AuthProfileSecrets"
    ) -> AuthProofState | None:
        """
        The state of the kind of a profile, what its client sees of it, so
        that a change of it forgets the callers of the profile; ``None`` not
        set up. ``secrets`` those of the profile, read once for every kind:
        a kind kept there tells its state by them, reading nothing. Here set
        up or not, a kind of no lock, kept elsewhere.
        """
        return AuthProofState.SET if await self.is_configured(profile_uid) else None

    @abc.abstractmethod
    async def verify(self, caller: "Caller", proof: ProofType) -> None:
        """
        Checks the proof of the caller.

        :raises AuthProofRefusedError: it is wrong.
        """
        raise NotImplementedError
