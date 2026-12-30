"""The callers of the sessions in memory."""

__all__ = ("AuthMemoryCallersCache",)

import datetime
import typing as t

from ingot_auth.caches import BaseAuthCallersCache
from ingot_auth.callers import AuthCaller

from .marks import AuthMemoryMarks


class AuthMemoryCallersCache(BaseAuthCallersCache):
    """
    The callers in memory, each with the time it expires at: an expired one is
    forgotten when it is got, the time from :meth:`_get_now`.
    """

    def __init__(self) -> None:
        super().__init__()
        self._callers: dict[str, tuple[str, AuthCaller, datetime.datetime]] = {}
        self._forgotten = AuthMemoryMarks()

    @t.override
    async def _get(self, token_hash: str, groups_digest: str) -> AuthCaller | None:
        try:
            digest, caller, expires_at = self._callers[token_hash]
        except KeyError:
            return None
        if expires_at <= self._get_now():
            del self._callers[token_hash]
            return None
        return caller if digest == groups_digest else None

    @t.override
    async def _put(
        self,
        token_hash: str,
        groups_digest: str,
        caller: AuthCaller,
        expires_at: datetime.datetime,
    ) -> None:
        if not self._forgotten.has(token_hash, self._get_now()):
            self._callers[token_hash] = (groups_digest, caller, expires_at)

    @t.override
    async def _forget(self, token_hash: str, until: datetime.datetime) -> None:
        self._forgotten.add(token_hash, until, self._get_now())
        self._callers.pop(token_hash, None)

    def _get_now(self) -> datetime.datetime:
        return datetime.datetime.now(datetime.UTC)
