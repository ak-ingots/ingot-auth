"""
The caller signed in, by a session, which the sessions form and the caches
keep, and what an operation on the caller's own takes it by.
"""

__all__ = ("AuthCaller", "AuthNotSignedInError", "get_signed_in")

import typing as t
from dataclasses import dataclass

from ingots.defaults.operations import Caller
from ingots.puer import UserError

if t.TYPE_CHECKING:
    from ingots.defaults.operations import OperationMetadata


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


class AuthNotSignedInError(UserError):
    """
    An operation on the caller's own, its profile, its sessions, run by one
    of no session: the root, a caller of the application's own. ``args`` are
    the message, then the uid of the caller.
    """

    args: tuple[str, str]

    @classmethod
    def for_uid(cls, uid: str) -> t.Self:
        return cls(f"the caller {uid!r} is not signed in", uid)

    @property
    def uid(self) -> str:
        return self.args[1]

    @t.override
    def __str__(self) -> str:
        return str(self.args[0])


def get_signed_in(metadata: "OperationMetadata") -> AuthCaller:
    """
    The caller of an operation on its own, its profile, its sessions.

    :raises AuthNotSignedInError: it has no session, the root.
    """
    caller = metadata.caller
    if not isinstance(caller, AuthCaller):
        raise AuthNotSignedInError.for_uid(caller.uid)
    return caller
