"""
The verifier of a kind of a proof: an adapter in a slot of ``auth.step_up``
of the unit where the secret of the kind lives, the password of the
methods, a factor, which knows nothing of the step-up.
"""

__all__ = ("BaseAuthProofVerifier",)

import abc
import typing as t

from ingots.puer import Entity

from ..data import AuthProof

if t.TYPE_CHECKING:
    from ingots.defaults.operations import Caller

    from ingot_auth.project import AuthProject


class BaseAuthProofVerifier[ProofType: AuthProof](Entity):
    """
    A kind of a proof: what a client gives, :meth:`get_proof_type`, whether a
    caller has it set up, and its check, the call bound by ``binding``, the
    hash of the session, the operation and its parameters, for a kind that
    needs it. ``auth.step_up`` takes its slots of verifiers for the kinds of
    the project, in their order.
    """

    project: "AuthProject"

    @abc.abstractmethod
    def get_proof_type(self) -> type[ProofType]:
        """The dataclass a client gives, the kind itself."""
        raise NotImplementedError

    @abc.abstractmethod
    async def is_configured(self, caller: "Caller") -> bool:
        """Whether the caller has set the kind up; ``False`` for no profile."""
        raise NotImplementedError

    @abc.abstractmethod
    async def verify(self, caller: "Caller", proof: ProofType, binding: str) -> None:
        """
        Checks the proof of the caller.

        :raises AuthProofRefusedError: it is wrong.
        """
        raise NotImplementedError
