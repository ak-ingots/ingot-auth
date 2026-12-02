"""The archive of the closed sessions."""

__all__ = ("BaseAuthClosedSessionsStorage",)

from ..archive import BaseAuthArchiveStorage
from .data import AuthClosedSessionQuery, AuthSessionRecord


class BaseAuthClosedSessionsStorage(
    BaseAuthArchiveStorage[AuthSessionRecord, AuthClosedSessionQuery]
):
    """
    The closed sessions, the record of the sign-ins: what a backend
    implements, an archive, a session in the slice of its ``closed_at``,
    moved there by :meth:`AuthSessionsStorage.close`, so that the open ones
    stay few, as many as the users signed in.
    """
