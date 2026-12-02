"""
An archive: the records of one kind kept in slices of time, each of its
bounds, cut by the archive itself of the slicing of its slot, searched a
slice at a time. Its registry of slices is the truth of their bounds, never
their names: slices of a day, a week, a month live side by side. An
application picks the slicing in the class of its storage::

    class AppActivitiesStorage(AuthMongoDbActivitiesStorage):
        slicing = Slot(AuthMonthlySlicing)
"""

__all__ = (
    "AuthDailySlicing",
    "AuthMonthlySlicing",
    "AuthSlice",
    "AuthSliceNotDeletableError",
    "AuthSliceNotFoundError",
    "AuthWeeklySlicing",
    "AuthYearlySlicing",
    "BaseAuthArchiveStorage",
    "BaseAuthSlicing",
)

import abc
import dataclasses
import datetime
import typing as t

from ingots.puer import Slot, Unit

from .data import AuthSlice
from .errors import AuthSliceNotDeletableError, AuthSliceNotFoundError
from .slicings import (
    AuthDailySlicing,
    AuthMonthlySlicing,
    AuthWeeklySlicing,
    AuthYearlySlicing,
    BaseAuthSlicing,
)


class BaseAuthArchiveStorage[RecordType, QueryType](Unit):
    """
    The facade of an archive: it cuts the slices of its slicing, the slot
    ``slicing``, none by default, and tells a backend which one a record goes
    to; the backend keeps them by its hooks, a slice a collection, a
    partition of a table, a list. A query is data, so that a backend turns it
    into its own, a filter, a ``WHERE``.

    The slices are cut before a transaction, by :meth:`prepare`, which
    :class:`~ingot_auth.storages.AuthStorage` calls as it begins one: the
    slice of now and the next once the last ends within :attr:`AHEAD`, so
    that a transaction writes into a slice cut before it began, as MongoDB
    asks; known by the process, the check reads nothing.
    """

    AHEAD: t.ClassVar = datetime.timedelta(days=1)

    slicing = Slot(BaseAuthSlicing)  # type: ignore[type-abstract]

    @t.final
    async def get_slices(self) -> tuple[AuthSlice, ...]:
        """The slices, read again, the newest first, each with its count."""
        slices = _sort(await self._get_slices(fresh=True))
        return tuple(
            [
                dataclasses.replace(kept, count=await self._count(kept))
                for kept in slices
            ]
        )

    @t.final
    async def prepare(self, now: datetime.datetime) -> None:
        """
        Cuts the slice of now, and the next once the last ends within
        :attr:`AHEAD`; out of a transaction.
        """
        await self._get_slice(now)
        last = _sort(await self._get_slices(fresh=False))[0]
        if last.until - now <= self.AHEAD:
            await self._get_slice(last.until)

    @t.final
    async def append(self, when: datetime.datetime, record: RecordType) -> None:
        """
        Keeps a record in the slice of its moment, in the transaction open, if
        one is, as the change it tells: one :meth:`prepare` cut, or cut now.
        """
        await self._append(await self._get_slice(when), record)

    @t.final
    async def find(self, slice_uid: str, query: QueryType) -> tuple[RecordType, ...]:
        """
        The records of a slice the query matches, the newest first.

        :raises AuthSliceNotFoundError: no slice has the uid.
        """
        for kept in await self._get_slices(fresh=True):
            if kept.uid == slice_uid:
                return await self._find(kept, query)
        raise AuthSliceNotFoundError.for_uid(slice_uid)

    @t.final
    async def delete(self, slice_uid: str, now: datetime.datetime) -> AuthSlice:
        """
        Deletes the oldest slice, ended by now, its records with it, out of a
        transaction: what is to be kept is the operator's to export before.
        Gives it, its count as it was.

        :raises AuthSliceNotFoundError: no slice has the uid.
        :raises AuthSliceNotDeletableError: not the oldest, or not ended.
        """
        slices = await self.get_slices()
        for kept in slices:
            if kept.uid == slice_uid:
                break
        else:
            raise AuthSliceNotFoundError.for_uid(slice_uid)
        if kept is not slices[-1] or kept.until > now:
            raise AuthSliceNotDeletableError.for_uid(slice_uid)
        await self._delete(kept)
        return kept

    async def _get_slice(self, when: datetime.datetime) -> AuthSlice:
        # the slices kept first, read again on a miss, then the one cut
        for fresh in (False, True):
            slices = await self._get_slices(fresh=fresh)
            if (kept := _cover(slices, when)) is not None:
                return kept
        since, until = self.slicing.get_period(when)
        since = max([since, *(s.until for s in slices if s.until <= when)])
        until = min([until, *(s.since for s in slices if s.since > when)])
        await self._add_slice(since.strftime("%Y%m%d%H%M"), since, until)
        kept = _cover(await self._get_slices(fresh=True), when)
        assert kept is not None, "a slice cut is read"
        return kept

    @abc.abstractmethod
    async def _get_slices(self, *, fresh: bool) -> tuple[AuthSlice, ...]:
        """
        The slices, in any order, their counts none: the registry read again
        if ``fresh``, else as the backend last read it, if it keeps it.
        """
        raise NotImplementedError(f"{type(self).__qualname__}._get_slices")

    @abc.abstractmethod
    async def _count(self, kept: AuthSlice) -> int:
        """How many records a slice holds, approximate if the backend counts so."""
        raise NotImplementedError(f"{type(self).__qualname__}._count")

    @abc.abstractmethod
    async def _add_slice(
        self, uid: str, since: datetime.datetime, until: datetime.datetime
    ) -> None:
        """
        Adds a slice, never in the transaction of the caller, so that a
        rollback keeps it; one of the same start added meanwhile, by another
        process, taken, nothing more.
        """
        raise NotImplementedError(f"{type(self).__qualname__}._add_slice")

    @abc.abstractmethod
    async def _append(self, kept: AuthSlice, record: RecordType) -> None:
        """Keeps a record in a slice, in the transaction open, if one is."""
        raise NotImplementedError(f"{type(self).__qualname__}._append")

    @abc.abstractmethod
    async def _find(self, kept: AuthSlice, query: QueryType) -> tuple[RecordType, ...]:
        """The records of a slice the query matches, the newest first."""
        raise NotImplementedError(f"{type(self).__qualname__}._find")

    @abc.abstractmethod
    async def _delete(self, kept: AuthSlice) -> None:
        """
        Deletes a slice and its records, out of a transaction: its entry
        first, so that no listing tells a slice whose records are gone.
        """
        raise NotImplementedError(f"{type(self).__qualname__}._delete")


def _sort(slices: tuple[AuthSlice, ...]) -> tuple[AuthSlice, ...]:
    return tuple(sorted(slices, key=lambda kept: kept.since, reverse=True))


def _cover(slices: tuple[AuthSlice, ...], when: datetime.datetime) -> AuthSlice | None:
    for kept in slices:
        if kept.since <= when < kept.until:
            return kept
    return None
