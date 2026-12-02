"""The registries in Redis."""

__all__ = ("AuthRedisRegistriesCache",)

import datetime
import typing as t

from ingot_auth.caches import BaseAuthItemCodec, BaseAuthRegistriesCache

from .base import AuthRedisCacheMixin


class AuthRedisRegistriesCache(AuthRedisCacheMixin, BaseAuthRegistriesCache):
    """The registries in Redis, each a list of its items by its codec."""

    @t.override
    async def _get[ItemType](
        self, key: str, codec: type[BaseAuthItemCodec[ItemType]]
    ) -> tuple[ItemType, ...] | None:
        value = await self._redis_get(self._redis_build_key("registry", key))
        if value is None:
            return None
        return tuple(codec.decode(item) for item in value)

    @t.override
    async def _put[ItemType](
        self,
        key: str,
        codec: type[BaseAuthItemCodec[ItemType]],
        items: tuple[ItemType, ...],
        expires_at: datetime.datetime,
    ) -> None:
        value = [codec.encode(item) for item in items]
        await self._redis_put(self._redis_build_key("registry", key), value, expires_at)

    @t.override
    async def _forget(self, key: str) -> None:
        await self._redis_forget(self._redis_build_key("registry", key))
