"""The password a kind of the proofs: its proof and the verifier of it."""

__all__ = ("AuthPasswordProof", "AuthPasswordVerifier")

import typing as t
from dataclasses import dataclass, field

from ingots.defaults.operations import Caller

from ingot_auth.caches import AuthCaller
from ingot_auth.storages import AuthSecretNotFoundError

from ..data import AuthProof
from ..errors import AuthProofRefusedError
from .base import BaseAuthProofVerifier


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthPasswordProof(AuthProof):
    """The password of the caller, given with a call: not in its ``repr``."""

    password: str = field(repr=False)


class AuthPasswordVerifier(BaseAuthProofVerifier[AuthPasswordProof]):
    """
    The password of ``auth.methods.password``, verified as a sign-in
    verifies it; the proof comes with the call it proves, so no binding.
    """

    @t.override
    def get_proof_type(self) -> type[AuthPasswordProof]:
        return AuthPasswordProof

    @t.override
    async def is_configured(self, caller: Caller) -> bool:
        if not isinstance(caller, AuthCaller):
            return False
        try:
            await self.project.auth.storage.profiles.secrets.get(caller.uid)
        except AuthSecretNotFoundError:
            return False
        return True

    @t.override
    async def verify(
        self, caller: Caller, proof: AuthPasswordProof, binding: str
    ) -> None:
        password = self.project.auth.methods.password
        if not await password.verify(password.normalize(proof.password), caller.uid):
            raise AuthProofRefusedError.for_kind(AuthPasswordProof)
