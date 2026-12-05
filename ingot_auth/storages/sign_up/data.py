"""What the storage of the sign-up keeps: the record of a sign-up."""

__all__ = ("AuthSignUpRecord",)

import datetime
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSignUpRecord:
    """
    What a sign-up happened on: the profile, the method, the time. Not a
    session: a sign-up opens none.
    """

    uid: str
    method: str
    signed_up_at: datetime.datetime
