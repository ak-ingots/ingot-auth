"""What the storage of the profiles keeps: the profiles, their identities."""

__all__ = (
    "AuthIdentity",
    "AuthProfile",
    "AuthProfileSecrets",
    "AuthPin",
)

import datetime
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthProfile:
    """A profile: ``uid`` is what the rest of an application knows the user by."""

    uid: str
    created_at: datetime.datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthPin:
    """
    The PIN of a profile: its hash, as its hasher makes it, never the PIN,
    and how many proofs by it failed in a row.
    """

    secret: str = field(repr=False)
    failures: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthProfileSecrets:
    """
    The secrets of a profile at once, each ``None`` not set: what the kinds of
    the step-up tell their state by, read once.
    """

    password: str | None = field(default=None, repr=False)
    pin: AuthPin | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthIdentity:
    """An identifier of a kind, bound to a profile: unique within its kind."""

    kind: str
    value: str = field(repr=False)
    profile_uid: str
