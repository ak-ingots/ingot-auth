"""
The caches of the auth: the interfaces a backend in ``ingot_auth.contrib.caches``
implements, for what lives minutes, not years, with what they keep and what
they raise, depending on no other part of the auth than the storages, whose
records they keep too. :class:`AuthCache` is the facade.
"""

__all__ = (
    "AuthAttempt",
    "AuthAttemptNotFoundError",
    "AuthCache",
    "AuthAttrCodec",
    "AuthCaller",
    "AuthSessionAttrCodec",
    "AuthSessionPresetBindingCodec",
    "AuthSessionPresetCodec",
    "AuthTagCodec",
    "BaseAuthAttemptsCache",
    "BaseAuthCallersCache",
    "BaseAuthItemCodec",
    "BaseAuthRegistriesCache",
    "BaseAuthSessionsCache",
)

from ingots.puer import Slot, Unit

from .attempts import BaseAuthAttemptsCache
from .callers import BaseAuthCallersCache
from .codecs import (
    AuthAttrCodec,
    AuthSessionAttrCodec,
    AuthSessionPresetBindingCodec,
    AuthSessionPresetCodec,
    AuthTagCodec,
    BaseAuthItemCodec,
)
from .data import AuthAttempt, AuthCaller
from .errors import AuthAttemptNotFoundError
from .registries import BaseAuthRegistriesCache
from .sessions import BaseAuthSessionsCache


class AuthCache(Unit):
    """
    The cache of the auth, every part of it abstract: a backend extends it
    with its own, and the project declares it in the slot of the auth.
    """

    attempts = Slot(BaseAuthAttemptsCache)  # type: ignore[type-abstract]
    sessions = Slot(BaseAuthSessionsCache)  # type: ignore[type-abstract]
    callers = Slot(BaseAuthCallersCache)  # type: ignore[type-abstract]
    registries = Slot(BaseAuthRegistriesCache)  # type: ignore[type-abstract]
