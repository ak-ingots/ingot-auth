"""
The guards of the step-up, strategies: whether a call of a protected
operation is proved, and by what.
"""

__all__ = (
    "AuthEveryCallGuard",
    "AuthOpenGuard",
    "AuthSignInGuard",
    "BaseAuthProofGuard",
)

import abc
import datetime
import typing as t

from ingots.puer import Entity

from ingot_auth.caches import AuthCaller

from .data import AuthProof
from .errors import (
    AuthProofNotConfiguredError,
    AuthProofRequiredError,
    AuthSignInRequiredError,
)

if t.TYPE_CHECKING:
    from ingots.defaults.operations import Caller

    from ingot_auth.project import AuthProject


class BaseAuthProofGuard(Entity):
    """
    How a protected operation is proved, a strategy: :meth:`prove` passes
    ``root`` and ``auth.system``, then its hook :meth:`_prove` passes the
    call or refuses it. Stateless: an operation proved otherwise takes a
    guard of its own, the state of the kinds being in their spaces.
    """

    project: "AuthProject"

    @t.final
    async def prove(self, caller: "Caller", proof: AuthProof | None) -> None:
        """
        Passes a call proved, or refuses it. ``root`` and ``auth.system``
        prove nothing, by name, not any caller without a session, so that a
        caller of a service of an application turns no protection off.
        """
        system = self.project.operations.callers.get_auth_system()
        if caller.is_root or caller.uid == system.uid:
            return
        await self._prove(caller, proof)

    @abc.abstractmethod
    async def _prove(self, caller: "Caller", proof: AuthProof | None) -> None:
        raise NotImplementedError


class AuthOpenGuard(BaseAuthProofGuard):
    """Nothing asked, whatever is given: the default of the project."""

    @t.override
    async def _prove(self, caller: "Caller", proof: AuthProof | None) -> None:
        pass


class AuthEveryCallGuard(BaseAuthProofGuard):
    """
    A proof with every call, of a kind among those of :meth:`_get_proof_types`,
    the project's by default, checked by the verifier of its type.
    """

    @t.override
    async def _prove(self, caller: "Caller", proof: AuthProof | None) -> None:
        """
        Takes the verifier of the type of the proof at once: what the caller
        has set up is the client's to know, by the metadata and the
        profile, so a call that does not fit is refused, none of the other
        kinds asked.

        :raises AuthProofRequiredError: no proof, or of a kind not accepted
            or the project has not; the kinds it accepts told, as those of
            an operation proved otherwise are not in the metadata; no
            failure counted.
        :raises AuthProofNotConfiguredError: a proof of a kind the caller
            has not set up.
        :raises AuthProofRefusedError: a wrong proof.
        """
        kinds = self._get_proof_types()
        kind = type(proof)
        # its exact type: a subclass of a kind is not that kind
        if proof is None or kind not in kinds:
            raise AuthProofRequiredError.for_kinds(kinds)
        verifier = self.project.auth.step_up.get_verifier(kind)
        if verifier is None:
            raise AuthProofRequiredError.for_kinds(kinds)
        # a caller of no profile, anonymous, has none set up
        if not isinstance(caller, AuthCaller) or not await verifier.is_configured(
            caller.uid
        ):
            raise AuthProofNotConfiguredError.for_kind(kind)
        await verifier.verify(caller, proof)

    def _get_proof_types(self) -> tuple[type[AuthProof], ...]:
        """The kinds it accepts: the project's, unless a guard narrows them."""
        return tuple(self.project.auth.step_up.get_verifiers())


class AuthSignInGuard(AuthEveryCallGuard):
    """
    The setup of a kind, ``auth.step_up.setup``: passed within
    ``AUTH_STEP_UP_SIGN_IN_SECONDS`` of the sign-in, the opening of the
    session; past it, a proof the profile has, as every call; with none
    given, a sign-in again, the client knowing by the profile that it has
    none to give. So a stolen token sets up no proof of its own.
    """

    @t.override
    async def _prove(self, caller: "Caller", proof: AuthProof | None) -> None:
        """
        :raises AuthSignInRequiredError: past the minutes, no proof given.
        """
        if isinstance(caller, AuthCaller) and await self._is_fresh(caller):
            return
        if proof is None:
            raise AuthSignInRequiredError.create()
        await super()._prove(caller, proof)

    @t.final
    async def _is_fresh(self, caller: AuthCaller) -> bool:
        auth = self.project.auth
        sessions = await auth.storage.sessions.get_open(caller.uid)
        opened_at = next(
            (s.opened_at for s in sessions if s.uid == caller.session_uid), None
        )
        if opened_at is None:
            return False
        seconds = self.project.settings.configs.AUTH_STEP_UP_SIGN_IN_SECONDS
        fresh = datetime.timedelta(seconds=seconds)
        return auth.sessions._get_now() - opened_at < fresh
