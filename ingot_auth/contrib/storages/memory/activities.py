"""The activity log in memory."""

__all__ = ("AuthMemoryActivitiesStorage",)

import datetime
import typing as t

from ingot_auth.storages import (
    AuthActivityQuery,
    AuthActivityRecord,
    AuthSlice,
    BaseAuthActivitiesStorage,
)

from .state import AuthMemoryStateMixin


class AuthMemoryActivitiesStorage(AuthMemoryStateMixin, BaseAuthActivitiesStorage):
    """
    The activity log in memory: a list a slice, the records in the order they
    came; the slices out of the transactions, as a backend cuts them.
    """

    MEMORY_OUTSIDE: t.ClassVar = frozenset({"_slices"})

    def __init__(self) -> None:
        super().__init__()
        self._slices: dict[str, AuthSlice] = {}
        self._records: dict[str, list[AuthActivityRecord]] = {}

    @t.override
    async def _get_slices(self, *, fresh: bool) -> tuple[AuthSlice, ...]:
        return tuple(self._slices.values())

    @t.override
    async def _count(self, kept: AuthSlice) -> int:
        return len(self._records.get(kept.uid, ()))

    @t.override
    async def _add_slice(
        self, uid: str, since: datetime.datetime, until: datetime.datetime
    ) -> None:
        self._slices.setdefault(
            uid, AuthSlice(uid=uid, since=since, until=until, count=0, location=uid)
        )

    @t.override
    async def _append(self, kept: AuthSlice, record: AuthActivityRecord) -> None:
        self._records.setdefault(kept.uid, []).append(record)

    @t.override
    async def _find(
        self, kept: AuthSlice, query: AuthActivityQuery
    ) -> tuple[AuthActivityRecord, ...]:
        records = self._records.get(kept.uid, [])
        found = [record for record in reversed(records) if _matches(record, query)]
        found.sort(key=lambda record: record.when, reverse=True)  # stable
        return tuple(found[: query.limit])


def _matches(record: AuthActivityRecord, query: AuthActivityQuery) -> bool:
    return (
        query.entity_type in (None, record.entity_type)
        and query.entity_uid in (None, record.entity_uid)
        and query.who in (None, record.who)
        and query.session_uid in (None, record.session_uid)
        and query.action in (None, record.action)
        and (query.since is None or record.when >= query.since)
        and (query.until is None or record.when < query.until)
    )
