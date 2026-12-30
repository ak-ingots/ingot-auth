"""The password a kind of the proofs: its proof and the verifier of it."""

__all__ = ("AuthPasswordProof", "AuthPasswordVerifier")

import typing as t
from dataclasses import dataclass, field

from ingots.defaults.operations import Caller

from ingot_auth.methods.errors import AuthMethodInvalidError
from ingot_auth.storages import AuthProfileSecrets, AuthSecretNotFoundError

from ..data import AuthProof, AuthProofState
from ..errors import AuthProofRefusedError
from .base import BaseAuthProofVerifier


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthPasswordProof(AuthProof):
    """The password of the caller, given with a call: not in its ``repr``."""

    password: str = field(repr=False)


class AuthPasswordVerifier(BaseAuthProofVerifier[AuthPasswordProof]):
    """
    The password of ``auth.methods.password``, verified as a sign-in
    verifies it.
    """

    @t.override
    def get_proof_type(self) -> type[AuthPasswordProof]:
        return AuthPasswordProof

    @t.override
    async def is_configured(self, profile_uid: str) -> bool:
        try:
            await self.project.auth.storage.profiles.secrets.get(profile_uid)
        except AuthSecretNotFoundError:
            return False
        return True

    @t.final
    @t.override
    async def get_state(
        self, profile_uid: str, secrets: AuthProfileSecrets
    ) -> AuthProofState | None:
        return AuthProofState.SET if secrets.password is not None else None

    @t.override
    async def verify(self, caller: Caller, proof: AuthPasswordProof) -> None:
        password_unit = self.project.auth.methods.password
        metadata = self.project.operations.create_metadata(caller=caller)
        try:
            password = await password_unit.normalize(proof.password, metadata)
        except AuthMethodInvalidError:
            raise AuthProofRefusedError.for_kind(AuthPasswordProof) from None
        if not await password_unit.verify(password, caller.uid):
            raise AuthProofRefusedError.for_kind(AuthPasswordProof)
