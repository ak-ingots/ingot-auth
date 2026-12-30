"""The contract of the storage of the activity log."""

__all__ = ("AuthActivitiesStorageContract", "create_record")

import dataclasses
import datetime
import decimal
import typing as t
from unittest import mock

from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthActivityRecord,
    AuthDailySlicing,
    AuthMonthlySlicing,
    AuthSliceNotDeletableError,
    AuthSliceNotFoundError,
    AuthWeeklySlicing,
)

from .base import BaseAuthContract
from .profiles import NOW

HOUR: t.Final = datetime.timedelta(hours=1)
UTC: t.Final = datetime.UTC
# the slice of NOW by the month, and by the day
NOVEMBER: t.Final = "202611010000"


def create_record(**changes: t.Any) -> AuthActivityRecord:
    """A record of an entity created by root."""
    record = AuthActivityRecord(
        who="root",
        session_uid=None,
        action=AuthActivityAction.CREATE,
        entity_type="auth.profiles.tags",
        entity_uid="1",
        context={},
        run_uid="r1",
        when=NOW,
    )
    return dataclasses.replace(record, **changes)


class AuthActivitiesStorageContract(BaseAuthContract):
    """
    The activity log of a storage, an archive: a record found as appended in
    the slice of its moment, its context as kept; found by each filter, the
    newest first, as many as the limit; the slices cut before a transaction,
    the next ahead, of the slicing of their time, kept out of it.
    """

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        # the slicing of the consumer is its own: the contract takes a month
        activities = type(self.project.auth.storage.activities)
        self.enterContext(
            mock.patch.object(activities, "slicing", AuthMonthlySlicing())
        )

    async def test_a_record_is_found_as_appended(self) -> None:
        activities_unit = self.project.auth.storage.activities
        context = {
            "flag": True,
            "count": 7,
            "price": decimal.Decimal("1.50"),
            "at": NOW,
            "name": "beta",
            "ids": [1, 3],
            "nested": {"kind": "email"},
        }
        record = create_record(session_uid="s1", context=context)
        await activities_unit.append(record.when, record)
        query = AuthActivityQuery()
        self.assertEqual(await activities_unit.find(NOVEMBER, query), (record,))
        (kept,) = await activities_unit.get_slices()
        self.assertEqual(
            (kept.uid, kept.since, kept.until, kept.count),
            (NOVEMBER, _at(2026, 11, 1), _at(2026, 12, 1), 1),
        )
        self.assertTrue(kept.location)

    async def test_the_records_are_found_by_their_filters(self) -> None:
        activities_unit = self.project.auth.storage.activities
        first = create_record()
        second = create_record(
            who="a1",
            session_uid="s1",
            action=AuthActivityAction.UPDATE,
            entity_type="auth.profiles",
            entity_uid="a1",
            when=NOW + HOUR,
        )
        third = create_record(entity_uid="2", when=NOW + 2 * HOUR)
        # by three processes, their clocks apart: not in the order of the times
        for record in (second, first, third):
            await activities_unit.append(record.when, record)
        for query, found in (
            (AuthActivityQuery(), (third, second, first)),
            (AuthActivityQuery(limit=2), (third, second)),
            (AuthActivityQuery(entity_type="auth.profiles.tags"), (third, first)),
            (
                AuthActivityQuery(entity_type="auth.profiles.tags", entity_uid="1"),
                (first,),
            ),
            (AuthActivityQuery(who="a1"), (second,)),
            (AuthActivityQuery(session_uid="s1"), (second,)),
            (AuthActivityQuery(action=AuthActivityAction.CREATE), (third, first)),
            (AuthActivityQuery(since=NOW + HOUR), (third, second)),
            (AuthActivityQuery(until=NOW + HOUR), (first,)),
            (AuthActivityQuery(who="nobody"), ()),
        ):
            with self.subTest(query=query):
                self.assertEqual(await activities_unit.find(NOVEMBER, query), found)

    async def test_a_slice_ending_soon_is_prepared_with_the_next(self) -> None:
        activities_unit = self.project.auth.storage.activities
        await activities_unit.prepare(_at(2026, 11, 30, 12))
        self.assertEqual(
            [kept.uid for kept in await activities_unit.get_slices()],
            ["202612010000", NOVEMBER],
        )
        await activities_unit.prepare(_at(2026, 11, 2))  # known, nothing more
        self.assertEqual(len(await activities_unit.get_slices()), 2)

    async def test_a_slicing_changed_takes_the_next_slice(self) -> None:
        activities_unit = self.project.auth.storage.activities
        for slicing, when in (
            (AuthMonthlySlicing(), NOW),
            (AuthDailySlicing(), _at(2026, 12, 1, 5)),  # the next day ahead
            (AuthWeeklySlicing(), _at(2026, 12, 3, 10)),  # the rest of a week
        ):
            with mock.patch.object(type(activities_unit), "slicing", slicing):
                await activities_unit.prepare(when)
        self.assertEqual(
            [(kept.since, kept.until) for kept in await activities_unit.get_slices()],
            [
                (_at(2026, 12, 3), _at(2026, 12, 7)),
                (_at(2026, 12, 2), _at(2026, 12, 3)),
                (_at(2026, 12, 1), _at(2026, 12, 2)),
                (_at(2026, 11, 1), _at(2026, 12, 1)),
            ],
        )

    async def test_a_pause_leaves_a_gap(self) -> None:
        activities_unit = self.project.auth.storage.activities
        for when in (NOW, _at(2027, 3, 15)):
            await activities_unit.append(when, create_record(when=when))
        self.assertEqual(
            [kept.uid for kept in await activities_unit.get_slices()],
            ["202703010000", NOVEMBER],
        )

    async def test_a_slice_cut_before_a_later_one_ends_where_it_begins(self) -> None:
        activities_unit = self.project.auth.storage.activities
        for slicing, when in (
            (AuthDailySlicing(), _at(2026, 11, 20, 5)),
            (AuthMonthlySlicing(), NOW),  # late, by a process of another slicing
        ):
            with mock.patch.object(type(activities_unit), "slicing", slicing):
                await activities_unit.append(when, create_record(when=when))
        since, until = _at(2026, 11, 20), _at(2026, 11, 21)
        self.assertEqual(
            [(s.since, s.until, s.count) for s in await activities_unit.get_slices()],
            [(since, until, 1), (_at(2026, 11, 1), since, 1)],
        )

    async def test_a_slice_outlives_the_transaction_that_cut_it(self) -> None:
        storage_unit = self.project.auth.storage
        with self.assertRaises(LookupError):
            async with storage_unit.transaction(owner=None):
                record = create_record()
                await storage_unit.activities.append(NOW, record)
                raise LookupError("rolled back")
        slices = await storage_unit.activities.get_slices()  # and the one of now
        self.assertIn(NOVEMBER, [kept.uid for kept in slices])
        query = AuthActivityQuery()
        self.assertEqual(await storage_unit.activities.find(NOVEMBER, query), ())
        record = create_record()
        await storage_unit.activities.append(NOW, record)
        self.assertEqual(await storage_unit.activities.find(NOVEMBER, query), (record,))

    async def test_a_slice_cut_twice_is_one(self) -> None:
        activities_unit = self.project.auth.storage.activities
        since, until = _at(2026, 11, 1), _at(2026, 12, 1)
        for _ in range(2):  # by two processes at once
            await activities_unit._add_slice(NOVEMBER, since, until)
        self.assertEqual(len(await activities_unit.get_slices()), 1)

    async def test_the_oldest_slice_ended_is_deleted_with_its_records(self) -> None:
        activities_unit = self.project.auth.storage.activities
        for when in (NOW, _at(2026, 12, 15), _at(2027, 1, 15)):
            await activities_unit.append(when, create_record(when=when))
        # the oldest, not ended yet
        with self.assertRaises(AuthSliceNotDeletableError) as caught:
            await activities_unit.delete(NOVEMBER, _at(2026, 11, 30))
        self.assertEqual(caught.exception.uid, NOVEMBER)
        # ended, not the oldest
        with self.assertRaises(AuthSliceNotDeletableError):
            await activities_unit.delete("202612010000", _at(2027, 2, 1))
        with self.assertRaises(AuthSliceNotFoundError):
            await activities_unit.delete("202001010000", _at(2027, 2, 1))
        deleted = await activities_unit.delete(NOVEMBER, _at(2026, 12, 1))
        self.assertEqual(
            (deleted.uid, deleted.since, deleted.until, deleted.count),
            (NOVEMBER, _at(2026, 11, 1), _at(2026, 12, 1), 1),
        )
        self.assertEqual(
            [kept.uid for kept in await activities_unit.get_slices()],
            ["202701010000", "202612010000"],
        )
        with self.assertRaises(AuthSliceNotFoundError):
            await activities_unit.find(NOVEMBER, AuthActivityQuery())
        # the next oldest goes then
        await activities_unit.delete("202612010000", _at(2027, 1, 1))
        query = AuthActivityQuery()
        self.assertEqual(len(await activities_unit.find("202701010000", query)), 1)
        # a record late cuts the slice again: those deleted are not back
        late = create_record(entity_uid="late")
        await activities_unit.append(late.when, late)
        self.assertEqual(await activities_unit.find(NOVEMBER, query), (late,))

    async def test_a_slice_of_nothing_is_not_found(self) -> None:
        activities_unit = self.project.auth.storage.activities
        with self.assertRaises(AuthSliceNotFoundError) as caught:
            await activities_unit.find(NOVEMBER, AuthActivityQuery())
        self.assertEqual(caught.exception.uid, NOVEMBER)


def _at(year: int, month: int, day: int, hour: int = 0) -> datetime.datetime:
    return datetime.datetime(year, month, day, hour, tzinfo=UTC)
