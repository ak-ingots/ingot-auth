"""The values the parts of the cache in Redis keep, as those of JSON."""

__all__ = ("build_json_time", "build_time")

import datetime


def build_json_time(time: datetime.datetime) -> str:
    return time.isoformat()


def build_time(data: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(data)
