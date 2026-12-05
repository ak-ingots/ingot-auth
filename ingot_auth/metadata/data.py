"""
The metadata: what the consumers of the auth need before a sign-up, a
sign-in, by the subdomains of the auth.
"""

__all__ = (
    "AuthMetadata",
    "AuthContextMetadata",
    "AuthMethodMetadata",
    "AuthStepUpMetadata",
)

import typing as t
from dataclasses import dataclass

if t.TYPE_CHECKING:
    from ingot_auth.attrs import AuthAttrInfo
    from ingot_auth.policies import AuthLengthConfig
    from ingot_auth.step_up import AuthProof


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthContextMetadata:
    """
    The context of a flow, its full name, and the attributes the client
    gives it, a value each by the name of its attribute, the last part of
    its full name.
    """

    name: str
    attrs: "tuple[AuthAttrInfo, ...]"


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
    """
    The metadata as a whole: the methods, the step-up, the attributes of a
    profile a user reads its own and the contexts of the flows.
    """

    methods: tuple[AuthMethodMetadata, ...]
    step_up: AuthStepUpMetadata
    profile_attrs: "tuple[AuthAttrInfo, ...]" = ()
    contexts: tuple[AuthContextMetadata, ...] = ()
