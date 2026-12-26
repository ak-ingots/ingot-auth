"""The activity log: what is recorded of a change, its slices, its auditors."""

import datetime


def at(year: int, month: int, day: int, hour: int = 0) -> datetime.datetime:
    return datetime.datetime(year, month, day, hour, tzinfo=datetime.UTC)
