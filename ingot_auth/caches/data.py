"""
What the caches keep of their own: the attempts, and the callers of the
sessions.
"""

__all__ = ("AuthAttempt", "AuthCaller")

import datetime
from dataclasses import dataclass

from ingots.defaults.operations import Caller


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthAttempt:
    """
    A flow waiting for an answer, a sign-up, a sign-in between its steps:
    ``id`` is what the client holds, random, the rest stays with the server.
    ``failures`` are the answers refused so far.
    """

    uid: str
    flow: str
    method: str
    state: object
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
