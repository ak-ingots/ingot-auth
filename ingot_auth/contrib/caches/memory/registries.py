"""The registries in memory."""

__all__ = ("AuthMemoryRegistriesCache",)

import datetime
import typing as t

from ingot_auth.caches import BaseAuthItemCodec, BaseAuthRegistriesCache


class AuthMemoryRegistriesCache(BaseAuthRegistriesCache):
    """
    The registries in memory, the items as they are, each registry with the
    time it expires at: forgotten when got expired, the time from
    :meth:`_get_now`.
    """

    def __init__(self) -> None:
        super().__init__()
        self._registries: dict[str, tuple[tuple[object, ...], datetime.datetime]] = {}

    @t.override
    async def _get[ItemType](
        self, key: str, codec: type[BaseAuthItemCodec[ItemType]]
    ) -> tuple[ItemType, ...] | None:
        try:
            items, expires_at = self._registries[key]
        except KeyError:
            return None
        if expires_at <= self._get_now():
            del self._registries[key]
            return None
        return t.cast("tuple[ItemType, ...]", items)  # put by the same key

    @t.override
    async def _put[ItemType](
        self,
        key: str,
        codec: type[BaseAuthItemCodec[ItemType]],
        items: tuple[ItemType, ...],
        expires_at: datetime.datetime,
    ) -> None:
        self._registries[key] = (items, expires_at)

    @t.override
    async def _forget(self, key: str) -> None:
        self._registries.pop(key, None)

    def _get_now(self) -> datetime.datetime:
        return datetime.datetime.now(datetime.UTC)
