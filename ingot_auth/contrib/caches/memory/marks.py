"""The marks of what a part of the cache in memory forgot."""

__all__ = ("AuthMemoryMarks",)

import typing as t

if t.TYPE_CHECKING:
    import datetime


class AuthMemoryMarks:
    """
    The keys forgotten, each till its time: those whose time is over go when
    another is added, so that they do not pile up.
    """

    def __init__(self) -> None:
        self._marks: dict[str, datetime.datetime] = {}

    def add(
        self, key: str, until: "datetime.datetime", now: "datetime.datetime"
    ) -> None:
        # the last added goes last: of one term each, the first are over first
        self._marks.pop(key, None)
        self._marks[key] = until
        while self._marks[first := next(iter(self._marks))] <= now:
            del self._marks[first]
            if not self._marks:
                break

    def has(self, key: str, now: "datetime.datetime") -> bool:
        until = self._marks.get(key)
        return until is not None and until > now
