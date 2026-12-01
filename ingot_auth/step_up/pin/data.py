"""The data of the PIN: the proof by it of a call of the step-up."""

__all__ = ("AuthPinProof",)

from dataclasses import dataclass, field

from ..data import AuthProof


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthPinProof(AuthProof):
    """The PIN of the caller, given with a call: not in its ``repr``."""

    pin: str = field(repr=False)
