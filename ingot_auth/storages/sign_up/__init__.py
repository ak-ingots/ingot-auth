"""The storage of the sign-up: its records."""

__all__ = (
    "AuthSignUpRecord",
    "AuthSignUpRecordNotFoundError",
    "AuthSignUpStorage",
    "BaseAuthSignUpRecordsStorage",
)

from ingots.puer import Slot, Unit

from .data import AuthSignUpRecord
from .errors import AuthSignUpRecordNotFoundError
from .records import BaseAuthSignUpRecordsStorage


class AuthSignUpStorage(Unit):
    """The storage of the sign-up, every part of it abstract."""

    records = Slot(BaseAuthSignUpRecordsStorage)  # type: ignore[type-abstract]
