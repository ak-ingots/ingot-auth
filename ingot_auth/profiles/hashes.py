"""The hash of what a client sees of a profile."""

__all__ = ("build_profile_hash",)

import datetime
import hashlib
import json
import typing as t

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrValue
    from ingot_auth.step_up import AuthProof


def build_profile_hash(
    attr_values: "Mapping[str, AuthAttrValue]",
    permissions: "Mapping[str, int]",
    proofs: "tuple[type[AuthProof], ...]",
    locked: "tuple[type[AuthProof], ...]" = (),
) -> str:
    """
    The hash of what a client sees of a profile, the values of its
    attributes, its permissions, the kinds
    of a proof it has set up and those locked: it changes with any of them,
    so that a client comparing it with its own knows to ask for the profile
    again.
    """
    content = [
        sorted(
            (name, type(value).__name__, _format(value))
            for name, value in attr_values.items()
        ),
        sorted(permissions.items()),
        sorted(f"{kind.__module__}.{kind.__qualname__}" for kind in proofs),
        sorted(f"{kind.__module__}.{kind.__qualname__}" for kind in locked),
    ]
    text = json.dumps(content, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def _format(value: "AuthAttrValue") -> str:
    # a time and a date of ISO 8601, the rest as their text
    if isinstance(value, datetime.date):
        return value.isoformat()
    return str(value)
