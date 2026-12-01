"""What a client sees of the profile of its caller."""

__all__ = ("AuthOwnProfile", "AuthOwnStepUp")

import typing as t
from dataclasses import dataclass

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.step_up import AuthProof
    from ingot_auth.storages import AuthAttrValue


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
    the ids of its tags, the values of its attributes by their ids, its
    permissions, a mask per domain, its step-up, and the hash of them all,
    which every reply tells, so that the client knows when to ask again.
    """

    tag_uids: frozenset[int]
    attr_values: "Mapping[int, AuthAttrValue]"
    permissions: "Mapping[str, int]"
    step_up: AuthOwnStepUp
    hash: str
