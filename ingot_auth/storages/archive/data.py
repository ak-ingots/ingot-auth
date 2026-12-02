"""What an archive keeps of its slices."""

__all__ = ("AuthSlice",)

import datetime
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSlice:
    """
    A slice of an archive: its uid, of its start, ``202612010000``; its
    bounds, ``since`` in, ``until`` out; how many records it holds,
    approximate where its storage counts so; where its storage keeps it, a
    collection of MongoDB, for an export by the tools of the storage.
    """

    uid: str
    since: datetime.datetime
    until: datetime.datetime
    count: int
    location: str
