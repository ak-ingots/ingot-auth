"""What the caches keep of their own: the attempts."""

__all__ = ("AuthAttempt",)

import datetime
import typing as t
from dataclasses import dataclass, field

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs.data import AuthAttrValue


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthAttempt:
    """
    A flow waiting for an answer, a sign-up, a sign-in between its steps:
    ``id`` is what the client holds, random, the rest stays with the server.
    ``context`` are the values of the context of the flow its start took,
    by their names; ``failures`` the answers refused so far.
    """

    uid: str
    flow: str
    method: str
    state: object = field(repr=False)
    context: "Mapping[str, AuthAttrValue]" = field(default_factory=dict)
    expires_at: datetime.datetime
    failures: int = 0
