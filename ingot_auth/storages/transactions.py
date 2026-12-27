"""The runs of a transaction, again on a conflict with another."""

__all__ = ("AuthTransactions",)

import asyncio
import contextlib
import random
import typing as t

from .errors import AuthWriteConflictError

if t.TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from . import AuthStorage


class AuthTransactions:
    """
    The runs of a transaction, what :meth:`AuthStorage.transactions` gives:
    one, and another after each conflict while the storage has a delay for it,
    till it is kept or the last of them raises.
    """

    def __init__(self, storage: "AuthStorage", owner: str | None) -> None:
        self._storage = storage
        self._owner = owner
        self._delays = [0.0, *storage.CONFLICT_DELAYS]
        self._is_over = False

    def __aiter__(self) -> t.Self:
        return self

    async def __anext__(self) -> contextlib.AbstractAsyncContextManager[None]:
        if self._is_over:
            raise StopAsyncIteration
        if delay := self._delays.pop(0):
            # about it, so that two which met do not meet again
            await asyncio.sleep(delay * random.uniform(0.5, 1.5))
        return self._run()

    @contextlib.asynccontextmanager
    async def _run(self) -> "AsyncIterator[None]":
        is_inside = self._storage.get_transaction() is not None
        try:
            async with self._storage.transaction(owner=self._owner):
                yield
        except AuthWriteConflictError:
            if is_inside or not self._delays:
                raise
        else:
            self._is_over = True
