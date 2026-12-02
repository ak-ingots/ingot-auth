"""The data of the slices of an archive."""

__all__ = ("AuthSliceDeleted",)

import datetime
from dataclasses import dataclass

from ingot_auth.activities.data import AuthActivityContext


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSliceDeleted(AuthActivityContext):
    """A slice deleted: its bounds, and how many records went with it."""

    since: datetime.datetime
    until: datetime.datetime
    count: int
