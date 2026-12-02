"""
The slicings of an archive: the period of the calendar a slice is cut of,
a strategy an application picks in the slot ``slicing`` of a unit of slices.
"""

__all__ = (
    "AuthDailySlicing",
    "AuthMonthlySlicing",
    "AuthWeeklySlicing",
    "AuthYearlySlicing",
    "BaseAuthSlicing",
)

import abc
import datetime
import typing as t

from ingots.puer import Entity

UTC: t.Final = datetime.UTC


class BaseAuthSlicing(Entity):
    """
    The period of the calendar that holds a moment, in UTC: its start and its
    end. An archive cuts a slice of it from the end of its last slice, if that
    is later, so that a slicing changed in the code takes the next slice, the
    first of it a part of its period.
    """

    @t.final
    def get_period(
        self, when: datetime.datetime
    ) -> tuple[datetime.datetime, datetime.datetime]:
        """The start and the end of the period of a moment, aware, in UTC."""
        start = self._get_start(when.astimezone(UTC))
        return start, self._get_end(start)

    @abc.abstractmethod
    def _get_start(self, when: datetime.datetime) -> datetime.datetime:
        """The start of the period of a moment in UTC."""
        raise NotImplementedError(f"{type(self).__qualname__}._get_start")

    @abc.abstractmethod
    def _get_end(self, start: datetime.datetime) -> datetime.datetime:
        """The end of the period of a start."""
        raise NotImplementedError(f"{type(self).__qualname__}._get_end")


def _get_day(when: datetime.datetime) -> datetime.datetime:
    return datetime.datetime(when.year, when.month, when.day, tzinfo=UTC)


class AuthDailySlicing(BaseAuthSlicing):
    """A slice a day."""

    @t.override
    def _get_start(self, when: datetime.datetime) -> datetime.datetime:
        return _get_day(when)

    @t.override
    def _get_end(self, start: datetime.datetime) -> datetime.datetime:
        return start + datetime.timedelta(days=1)


class AuthWeeklySlicing(BaseAuthSlicing):
    """A slice a week of ISO, from Monday: a week of two years is one slice."""

    @t.override
    def _get_start(self, when: datetime.datetime) -> datetime.datetime:
        return _get_day(when) - datetime.timedelta(days=when.weekday())

    @t.override
    def _get_end(self, start: datetime.datetime) -> datetime.datetime:
        return start + datetime.timedelta(weeks=1)


class AuthMonthlySlicing(BaseAuthSlicing):
    """A slice a month."""

    @t.override
    def _get_start(self, when: datetime.datetime) -> datetime.datetime:
        return datetime.datetime(when.year, when.month, 1, tzinfo=UTC)

    @t.override
    def _get_end(self, start: datetime.datetime) -> datetime.datetime:
        years, month = divmod(start.month, 12)
        return datetime.datetime(start.year + years, month + 1, 1, tzinfo=UTC)


class AuthYearlySlicing(BaseAuthSlicing):
    """A slice a year."""

    @t.override
    def _get_start(self, when: datetime.datetime) -> datetime.datetime:
        return datetime.datetime(when.year, 1, 1, tzinfo=UTC)

    @t.override
    def _get_end(self, start: datetime.datetime) -> datetime.datetime:
        return datetime.datetime(start.year + 1, 1, 1, tzinfo=UTC)
