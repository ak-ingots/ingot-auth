"""
The storage of the activity log: the records of the changes of state, kept
as written, appended and found, never changed, in the slices of an archive.
"""

__all__ = (
    "AuthActivityAction",
    "AuthActivityQuery",
    "AuthActivityRecord",
    "BaseAuthActivitiesStorage",
)

from ..archive import BaseAuthArchiveStorage
from .data import AuthActivityAction, AuthActivityQuery, AuthActivityRecord


class BaseAuthActivitiesStorage(
    BaseAuthArchiveStorage[AuthActivityRecord, AuthActivityQuery]
):
    """
    The storage of the activity log: what a backend implements, an archive. A
    record is appended into the slice of its ``when``, in the transaction
    open, if one is, as the change it tells; the context a map of plain
    values, numbers, texts, decimals, times, lists and maps of them, given
    back as kept.
    """
