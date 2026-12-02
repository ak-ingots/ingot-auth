"""
The registries: what the profiles and the sessions may hold, declared by the
administrator. An item has an explicit id, the same in every environment and
never reused, and a name for people: the tags and the attributes of the
profiles, the attributes of the sessions. The items and their storages are in
:mod:`ingot_auth.storages`; here the base of their units, which reads them
through the cache, and of their operations, those of their commands in
:mod:`ingot_auth.cli.registry`.
"""

__all__ = ("AuthItemInvalidError", "BaseAuthRegistryUnit")

import abc
import datetime
import typing as t
from collections.abc import Awaitable, Callable

from ingots.defaults.operations import OperationsOwner
from ingots.puer import Unit

from ingot_auth.caches import BaseAuthItemCodec
from ingot_auth.storages import AuthItem, BaseAuthRegistryStorage

from .errors import AuthItemInvalidError

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject


class BaseAuthRegistryUnit[ItemType: AuthItem](OperationsOwner, Unit):
    """
    A registry: :meth:`get_all` reads its items through the cache of the
    auth, :meth:`forget` drops them after a change commits, which its
    operations do; a subclass gives its storage and the codec of its items.
    Kept :attr:`CACHE_TTL` at most, so that a change missed by a crash before
    its forgetting lasts no longer.
    """

    CACHE_TTL: t.ClassVar = datetime.timedelta(minutes=10)

    project: "AuthProject"

    @t.final
    async def get_all(self) -> tuple[ItemType, ...]:
        """The items, by id, from the cache, or the storage and kept."""
        storage = self._get_storage()
        return await self._get_cached(
            storage.REGISTRY, self._get_codec(), storage.get_all
        )

    @t.final
    async def forget(self) -> None:
        """Forgets what the cache keeps of the registry, after a change commits."""
        for key in self._get_cache_keys():
            await self.project.auth.cache.registries.forget(key)

    @t.final
    async def _get_cached[CachedType](
        self,
        key: str,
        codec: type[BaseAuthItemCodec[CachedType]],
        read: Callable[[], Awaitable[tuple[CachedType, ...]]],
    ) -> tuple[CachedType, ...]:
        cache = self.project.auth.cache.registries
        if (items := await cache.get(key, codec)) is not None:
            return items
        items = await read()
        expires_at = datetime.datetime.now(datetime.UTC) + self.CACHE_TTL
        await cache.put(key, codec, items, expires_at)
        return items

    def _get_cache_keys(self) -> tuple[str, ...]:
        """The keys of the cache a change of the registry drops: its own."""
        return (self._get_storage().REGISTRY,)

    @abc.abstractmethod
    def _get_storage(self) -> BaseAuthRegistryStorage[ItemType]:
        raise NotImplementedError(f"{type(self).__qualname__}._get_storage")

    @abc.abstractmethod
    def _get_codec(self) -> type[BaseAuthItemCodec[ItemType]]:
        raise NotImplementedError(f"{type(self).__qualname__}._get_codec")
