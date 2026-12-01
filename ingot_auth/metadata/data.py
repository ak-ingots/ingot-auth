"""
The metadata: what the consumers of the auth need to read a profile and to
give a sign-up, a sign-in what it asks for, by the subdomains of the auth.
Each is flat lists, linked by ids: a consumer builds what it needs of them.
"""

__all__ = (
    "AuthMetadata",
    "AuthMethodMetadata",
    "AuthProfileMetadata",
    "AuthSessionMetadata",
    "AuthStepUpMetadata",
)

import typing as t
from dataclasses import dataclass

from ingot_auth.storages import (
    AuthAttr,
    AuthSessionAttr,
    AuthSessionPreset,
    AuthSessionPresetBinding,
    AuthTag,
)

if t.TYPE_CHECKING:
    from ingot_auth.policies import AuthLengthConfig
    from ingot_auth.step_up import AuthProof


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthProfileMetadata:
    """The registries of the profiles: the ids a profile holds, with their names."""

    tags: tuple[AuthTag, ...]
    attrs: tuple[AuthAttr, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSessionMetadata:
    """
    What a client gives of a session: the attributes whose source is the
    client, the others are not for it; the presets, and their bindings to
    those attributes.
    """

    attrs: tuple[AuthSessionAttr, ...]
    presets: tuple[AuthSessionPreset, ...]
    bindings: tuple[AuthSessionPresetBinding, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthMethodMetadata:
    """
    A method of the project: its name, the path of its slot, and whether each
    flow is open, closed as well when the method does not take it.
    """

    name: str
    sign_up: bool
    sign_in: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthStepUpMetadata:
    """
    The step-up: the kinds of a proof of the project, in the order of
    preference, whatever its guard; and what a kind needs a client to know
    of it, the lengths of a PIN, of a project that takes it, so that a form
    checks it before the call.
    """

    kinds: "tuple[type[AuthProof], ...]"
    pin_lengths: "AuthLengthConfig | None" = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthMetadata:
    """The metadata as a whole, a part a subdomain, and the methods."""

    profile: AuthProfileMetadata
    session: AuthSessionMetadata
    methods: tuple[AuthMethodMetadata, ...]
    step_up: AuthStepUpMetadata
