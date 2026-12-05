"""What a client sees of the profile of its caller."""

__all__ = ("AuthOwnProfile", "AuthOwnStepUp")

import typing as t
from dataclasses import dataclass

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrValue
    from ingot_auth.step_up import AuthProof


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthOwnStepUp:
    """
    The step-up of a profile: the kinds of a proof it has set up, of those of
    the metadata, and of them those locked after their failures, a PIN, so
    that the client leads to set it again.
    """

    kinds: "tuple[type[AuthProof], ...]"
    locked: "tuple[type[AuthProof], ...]" = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthOwnProfile:
    """
    The profile of the caller as its client sees it, to build its interface:
    the values of the attributes it may read its own, by their full names,
    its permissions, a mask per domain, its step-up, and the hash of them all,
    which every reply tells, so that the client knows when to ask again.
    """

    attr_values: "Mapping[str, AuthAttrValue]"
    permissions: "Mapping[str, int]"
    step_up: AuthOwnStepUp
    hash: str
