"""The PINs in memory."""

__all__ = ("AuthMemoryPinsStorage",)

import dataclasses
import typing as t

from ingot_auth.storages import AuthPin, AuthPinNotFoundError, BaseAuthPinsStorage

from ..state import AuthMemoryStateMixin


class AuthMemoryPinsStorage(AuthMemoryStateMixin, BaseAuthPinsStorage):
    """The PINs in memory, by the uids of their profiles."""

    def __init__(self) -> None:
        super().__init__()
        self._pins: dict[str, AuthPin] = {}

    @t.override
    async def _put(self, uid: str, secret: str) -> None:
        self._pins[uid] = AuthPin(secret=secret)

    @t.override
    async def _get(self, uid: str) -> AuthPin:
        try:
            return self._pins[uid]
        except KeyError:
            raise AuthPinNotFoundError.for_uid(uid) from None

    @t.override
    async def _delete(self, uid: str) -> None:
        self._pins.pop(uid, None)

    @t.override
    async def _add_failure(self, uid: str) -> int:
        pin = await self._get(uid)
        self._pins[uid] = dataclasses.replace(pin, failures=pin.failures + 1)
        return pin.failures + 1

    @t.override
    async def _reset_failures(self, uid: str) -> None:
        if (pin := self._pins.get(uid)) is not None:
            self._pins[uid] = dataclasses.replace(pin, failures=0)
