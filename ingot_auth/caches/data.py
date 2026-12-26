"""
What the caches keep of their own: the attempts, and the callers of the
sessions.
"""

__all__ = ("AuthAttempt", "AuthCaller")

import datetime
import typing as t
from dataclasses import dataclass, field

from ingots.defaults.operations import Caller

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs.data import AuthAttrValue


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthAttempt:
    """
    A flow waiting for an answer, a sign-up, a sign-in between its steps:
    ``id`` is what the client holds, random, the rest stays with the server.
    ``context`` are the values of the context of the flow its start took,
    by their names; ``failures`` the answers refused so far.
    """

    uid: str
    flow: str
    method: str
    state: object = field(repr=False)
    context: "Mapping[str, AuthAttrValue]" = field(default_factory=dict)
    expires_at: datetime.datetime
    failures: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthCaller(Caller):
    """
    A caller signed in: the uid of its profile, the permissions the access
    gives it, the uid of its session, which only the operations of the
    sessions read, and the hash of what its client sees of its profile,
    computed once, when the caller is formed, and told in the replies.
    """

    session_uid: str
    profile_hash: str
