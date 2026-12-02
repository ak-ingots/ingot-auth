"""
The storage of the PINs: the hash of the PIN of a profile, one a profile, by
its uid, and the count of the failures of a proof by it, kept beside it, so
that a lock holds whatever the session or the process.
"""

__all__ = ("BaseAuthPinsStorage",)

import abc
import typing as t

from ingots.puer import Entity

from ..owners import check_owner
from .data import AuthPin


class BaseAuthPinsStorage(Entity):
    """The storage of the PINs: what a backend implements."""

    @t.final
    async def put(self, uid: str, secret: str) -> None:
        """Keeps the hash of the PIN of a profile, in place of one, no failure."""
        check_owner(uid)
        await self._put(uid, secret)

    @t.final
    async def get(self, uid: str) -> AuthPin:
        """
        The PIN of a profile, its hash and its failures.

        :raises AuthPinNotFoundError: it has none.
        """
        return await self._get(uid)

    @t.final
    async def delete(self, uid: str) -> None:
        """Drops the PIN of a profile; none is no error."""
        check_owner(uid)
        await self._delete(uid)

    @t.final
    async def add_failure(self, uid: str) -> int:
        """
        Counts a failure of the PIN of a profile, at once whatever runs
        beside: how many there are now.

        :raises AuthPinNotFoundError: it has none.
        """
        check_owner(uid)
        return await self._add_failure(uid)

    @t.final
    async def reset_failures(self, uid: str) -> None:
        """Its failures back to none; a profile of no PIN, nothing."""
        check_owner(uid)
        await self._reset_failures(uid)

    @abc.abstractmethod
    async def _put(self, uid: str, secret: str) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._put")

    @abc.abstractmethod
    async def _get(self, uid: str) -> AuthPin:
        raise NotImplementedError(f"{type(self).__qualname__}._get")

    @abc.abstractmethod
    async def _delete(self, uid: str) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._delete")

    @abc.abstractmethod
    async def _add_failure(self, uid: str) -> int:
        raise NotImplementedError(f"{type(self).__qualname__}._add_failure")

    @abc.abstractmethod
    async def _reset_failures(self, uid: str) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._reset_failures")
