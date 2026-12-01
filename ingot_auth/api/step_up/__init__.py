"""
The proofs of the step-up as messages: the one place that knows the names
of the kinds, the fields of the ``oneof`` of ``Proof``, and maps them to
their dataclasses and back. A kind of no field of the contract is told to
no client.
"""

__all__ = (
    "PROOF_FIELDS",
    "get_proof_names",
    "parse_proof",
)

import typing as t

from ingot_auth.step_up import AuthPasswordProof, AuthProof
from ingot_auth.step_up.pin import AuthPinProof

from .v1 import step_up_pb2

if t.TYPE_CHECKING:
    from collections.abc import Iterable

PROOF_FIELDS: t.Final[dict[type[AuthProof], str]] = {
    AuthPasswordProof: "password",
    AuthPinProof: "pin",
}


def parse_proof(message: step_up_pb2.Proof) -> AuthProof | None:
    """Internal: the proof of a request, ``None`` for none given."""
    match message.WhichOneof("kind"):
        case "password":
            return AuthPasswordProof(password=message.password.password)
        case "pin":
            return AuthPinProof(pin=message.pin.pin)
        case _:
            return None


def get_proof_names(kinds: "Iterable[type[AuthProof]]") -> list[str]:
    """Internal: the fields of the kinds the contract has, in their order."""
    return [PROOF_FIELDS[kind] for kind in kinds if kind in PROOF_FIELDS]
