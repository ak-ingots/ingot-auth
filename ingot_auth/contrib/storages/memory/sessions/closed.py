"""The closed sessions in memory."""

__all__ = ("AuthMemoryClosedSessionsStorage",)

import datetime
import typing as t

from ingot_auth.storages import (
    AuthClosedSessionQuery,
    AuthSessionRecord,
    BaseAuthClosedSessionsStorage,
)

from ..archive import AuthMemoryArchiveMixin


class AuthMemoryClosedSessionsStorage(
    AuthMemoryArchiveMixin[AuthSessionRecord, AuthClosedSessionQuery],
    BaseAuthClosedSessionsStorage,
):
    """The closed sessions in memory, an archive."""

    @t.override
    def _memory_matches(
        self, record: AuthSessionRecord, query: AuthClosedSessionQuery
    ) -> bool:
        return query.profile_uid in (None, record.profile_uid)

    @t.override
    def _memory_get_moment(self, record: AuthSessionRecord) -> datetime.datetime:
        return t.cast(datetime.datetime, record.closed_at)  # closed, so set

    @t.override
    def _memory_get_limit(self, query: AuthClosedSessionQuery) -> int:
        return query.limit
