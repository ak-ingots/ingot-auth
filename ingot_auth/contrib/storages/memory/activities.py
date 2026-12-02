"""The activity log in memory."""

__all__ = ("AuthMemoryActivitiesStorage",)

import datetime
import typing as t

from ingot_auth.storages import (
    AuthActivityQuery,
    AuthActivityRecord,
    BaseAuthActivitiesStorage,
)

from .archive import AuthMemoryArchiveMixin


class AuthMemoryActivitiesStorage(
    AuthMemoryArchiveMixin[AuthActivityRecord, AuthActivityQuery],
    BaseAuthActivitiesStorage,
):
    """The activity log in memory, an archive."""

    @t.override
    def _memory_matches(
        self, record: AuthActivityRecord, query: AuthActivityQuery
    ) -> bool:
        return (
            query.entity_type in (None, record.entity_type)
            and query.entity_uid in (None, record.entity_uid)
            and query.who in (None, record.who)
            and query.session_uid in (None, record.session_uid)
            and query.action in (None, record.action)
            and (query.since is None or record.when >= query.since)
            and (query.until is None or record.when < query.until)
        )

    @t.override
    def _memory_get_moment(self, record: AuthActivityRecord) -> datetime.datetime:
        return record.when

    @t.override
    def _memory_get_limit(self, query: AuthActivityQuery) -> int:
        return query.limit
