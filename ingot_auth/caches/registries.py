"""
The cache of the registries: each read whole, by the key of its registry,
forgotten after a change of it commits, so that a read of the metadata, the
start of a sign-in, finds it here before the storage.
"""

__all__ = ("BaseAuthRegistriesCache",)

import abc
import datetime
import typing as t

from ingots.puer import Entity

from .codecs import BaseAuthItemCodec


class BaseAuthRegistriesCache(Entity):
    """
    The registries, each whole by its key, until a time: what a backend of
    the cache implements, the codec of the items for a backend of text.
    """

    @t.final
    async def get[ItemType](
        self, key: str, codec: type[BaseAuthItemCodec[ItemType]]
    ) -> tuple[ItemType, ...] | None:
        """The items of a registry, ``None`` if missed or expired."""
        return await self._get(key, codec)

    @t.final
    async def put[ItemType](
        self,
        key: str,
        codec: type[BaseAuthItemCodec[ItemType]],
        items: tuple[ItemType, ...],
        expires_at: datetime.datetime,
    ) -> None:
        """Keeps the items of a registry until the time."""
        await self._put(key, codec, items, expires_at)

    @t.final
    async def forget(self, key: str) -> None:
        """Forgets the items of a registry, if kept."""
        await self._forget(key)

    @abc.abstractmethod
    async def _get[ItemType](
        self, key: str, codec: type[BaseAuthItemCodec[ItemType]]
    ) -> tuple[ItemType, ...] | None:
        raise NotImplementedError(f"{type(self).__qualname__}._get")

    @abc.abstractmethod
    async def _put[ItemType](
        self,
        key: str,
        codec: type[BaseAuthItemCodec[ItemType]],
        items: tuple[ItemType, ...],
        expires_at: datetime.datetime,
    ) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._put")

    @abc.abstractmethod
    async def _forget(self, key: str) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._forget")
