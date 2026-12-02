"""An archive in memory."""

__all__ = ("AuthMemoryArchiveMixin",)

import abc
import datetime
import typing as t

from ingot_auth.storages import AuthSlice

from .state import AuthMemoryStateMixin


class AuthMemoryArchiveMixin[RecordType, QueryType](AuthMemoryStateMixin):
    """
    An archive in memory: a list a slice, the records in the order they
    came; the slices out of the transactions, as a backend cuts them.
    """

    MEMORY_OUTSIDE: t.ClassVar = frozenset({"_slices"})

    def __init__(self) -> None:
        super().__init__()
        self._slices: dict[str, AuthSlice] = {}
        self._records: dict[str, list[RecordType]] = {}

    async def _get_slices(self, *, fresh: bool) -> tuple[AuthSlice, ...]:
        return tuple(self._slices.values())

    async def _count(self, kept: AuthSlice) -> int:
        return len(self._records.get(kept.uid, ()))

    async def _add_slice(
        self, uid: str, since: datetime.datetime, until: datetime.datetime
    ) -> None:
        self._slices.setdefault(
            uid, AuthSlice(uid=uid, since=since, until=until, count=0, location=uid)
        )

    async def _delete(self, kept: AuthSlice) -> None:
        del self._slices[kept.uid]
        self._records.pop(kept.uid, None)

    async def _append(self, kept: AuthSlice, record: RecordType) -> None:
        self._records.setdefault(kept.uid, []).append(record)

    async def _find(self, kept: AuthSlice, query: QueryType) -> tuple[RecordType, ...]:
        records = self._records.get(kept.uid, [])
        found = [
            record
            for record in reversed(records)
            if self._memory_matches(record, query)
        ]
        found.sort(key=self._memory_get_moment, reverse=True)  # stable
        return tuple(found[: self._memory_get_limit(query)])

    @abc.abstractmethod
    def _memory_matches(self, record: RecordType, query: QueryType) -> bool:
        raise NotImplementedError(f"{type(self).__qualname__}._memory_matches")

    @abc.abstractmethod
    def _memory_get_moment(self, record: RecordType) -> datetime.datetime:
        """The moment of a record, the newest first."""
        raise NotImplementedError(f"{type(self).__qualname__}._memory_get_moment")

    @abc.abstractmethod
    def _memory_get_limit(self, query: QueryType) -> int:
        raise NotImplementedError(f"{type(self).__qualname__}._memory_get_limit")
