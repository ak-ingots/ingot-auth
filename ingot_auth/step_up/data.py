"""What a client gives with a call to prove it."""

__all__ = ("AuthProof",)

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthProof:
    """
    A proof of a call, empty: each kind a subclass, its type the kind, the
    field of the ``oneof`` of ``Proof`` of the contract its transport maps it
    to. A base, not a union, so that a kind of a contrib is one subclass
    more; a secret of a kind takes ``repr=False``.
    """
