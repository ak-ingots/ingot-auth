"""What the storage of the sessions keeps: the sessions and why they close."""

__all__ = (
    "AuthClosedSessionQuery",
    "AuthSessionCloseReason",
    "AuthSessionRecord",
)

import datetime
import enum
import typing as t
from dataclasses import dataclass, field

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs.data import AuthAttrValue


class AuthSessionCloseReason(enum.StrEnum):
    """Why a session closed."""

    SIGNED_OUT = "signed_out"
    REVOKED = "revoked"
    EVICTED = "evicted"
    EXPIRED_IDLE = "expired_idle"
    EXPIRED_ABSOLUTE = "expired_absolute"


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSessionRecord:
    """
    A session, open or closed, the record of a sign-in: ``uid`` is public,
    and never authenticates; ``profile_uid`` is that of its profile, its own
    uid the one of a session; ``token_hash`` is the sha256 of the token, which the
    server never keeps. ``context`` are the values of the context of its
    sign-in, by their names. ``seen_at`` is the time it was seen at last,
    that of its sign-in at first, written as the strategy of the lifetime
    says. A closed one has the time and the reason it closed at; who closed
    it, the activity log tells.
    """

    uid: str
    profile_uid: str
    method: str
    token_hash: str
    opened_at: datetime.datetime
    seen_at: datetime.datetime
    closed_at: datetime.datetime | None = None
    close_reason: AuthSessionCloseReason | None = None
    context: "Mapping[str, AuthAttrValue]" = field(default_factory=dict)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthClosedSessionQuery:
    """
    What the closed sessions of a slice found match: of a profile, or of
    every one; the latest closed first, ``limit`` at most.
    """

    profile_uid: str | None = None
    limit: int = 100
