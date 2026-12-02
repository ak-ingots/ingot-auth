"""The contract of the transactions of a storage, over all its storages."""

__all__ = ("AuthStorageTransactionsContract",)

import contextlib

from ingot_auth.storages import (
    AuthAttrType,
    AuthProfile,
    AuthSessionAttr,
    AuthSessionAttrSource,
    AuthTag,
    AuthTransactionError,
)

from .base import BaseAuthContract
from .profiles import NOW

BETA = AuthTag(uid=1, name="beta")
DEVICE = AuthSessionAttr(
    uid=1, name="device", type=AuthAttrType.STR, source=AuthSessionAttrSource.CLIENT
)


class AuthStorageTransactionsContract(BaseAuthContract):
    """
    The transactions of a storage: they span its storages, here a registry of
    the profiles and one of the sessions; each of one owner, whose data
    alone it writes, the global data aside (ADR 0021).
    """

    async def write(self) -> None:
        storage = self.project.auth.storage
        await storage.profiles.tags.create(BETA)
        await storage.sessions.attrs.create(DEVICE)

    async def assert_written(self, written: bool) -> None:
        storage = self.project.auth.storage
        self.assertEqual(
            (
                await storage.profiles.tags.get_all(),
                await storage.sessions.attrs.get_all(),
            ),
            ((BETA,), (DEVICE,)) if written else ((), ()),
        )

    async def test_a_commit_keeps_what_is_written(self) -> None:
        storage = self.project.auth.storage
        await storage.begin(owner=None)
        await self.write()
        await storage.commit()
        await self.assert_written(True)

    async def test_a_rollback_undoes_what_is_written(self) -> None:
        storage = self.project.auth.storage
        await storage.begin(owner=None)
        await self.write()
        await storage.rollback()
        await self.assert_written(False)

    async def test_a_rollback_keeps_what_was_there(self) -> None:
        storage = self.project.auth.storage
        await storage.profiles.tags.create(BETA)
        await storage.begin(owner=None)
        await storage.profiles.tags.rename(1, "preview")
        await storage.rollback()
        self.assertEqual(await storage.profiles.tags.get_all(), (BETA,))

    async def test_a_block_is_committed(self) -> None:
        async with self.project.auth.storage.transaction(owner=None):
            await self.write()
        await self.assert_written(True)

    async def test_a_block_raising_is_rolled_back(self) -> None:
        with self.assertRaises(LookupError):
            async with self.project.auth.storage.transaction(owner=None):
                await self.write()
                raise LookupError
        await self.assert_written(False)

    async def test_a_block_inside_another_is_the_other(self) -> None:
        storage = self.project.auth.storage
        with self.assertRaises(LookupError):
            async with storage.transaction(owner=None):
                async with storage.transaction(owner=None):
                    await self.write()
                raise LookupError
        await self.assert_written(False)

    async def test_the_transaction_is_over_after_it_ends(self) -> None:
        storage = self.project.auth.storage
        async with storage.transaction(owner=None):
            self.assertIsNotNone(storage.get_transaction())
        self.assertIsNone(storage.get_transaction())
        await storage.begin(owner=None)
        await storage.rollback()
        self.assertIsNone(storage.get_transaction())

    async def test_a_transaction_is_begun_once(self) -> None:
        storage = self.project.auth.storage
        await storage.begin(owner=None)
        with self.assertRaises(AuthTransactionError):
            await storage.begin(owner=None)
        await storage.rollback()

    async def test_none_is_ended_unless_begun(self) -> None:
        storage = self.project.auth.storage
        for end in (storage.commit, storage.rollback):
            with self.assertRaises(AuthTransactionError):
                await end()

    async def test_a_transaction_of_an_owner_writes_its_data_alone(self) -> None:
        storage = self.project.auth.storage
        profiles = storage.profiles
        async with storage.transaction(owner="a1"):
            await profiles.create(AuthProfile(uid="a1", created_at=NOW))
            await profiles.values.set_tags("a1", frozenset({1}))
            await profiles.tags.create(BETA)  # global data, the debt of a sign-up
            with self.assertRaises(AuthTransactionError):
                await profiles.values.set_tags("b2", frozenset({1}))
            with self.assertRaises(AuthTransactionError):
                await profiles.create(AuthProfile(uid="b2", created_at=NOW))
        # out of a transaction, any owner
        await profiles.create(AuthProfile(uid="b2", created_at=NOW))

    async def test_a_transaction_of_the_global_data_writes_no_owner(self) -> None:
        storage = self.project.auth.storage
        with self.assertRaises(AuthTransactionError) as caught:
            async with storage.transaction(owner=None):
                await storage.profiles.secrets.put("a1", "hash")
        self.assertIn("'a1'", str(caught.exception))

    async def test_a_block_inside_another_is_of_its_owner(self) -> None:
        storage = self.project.auth.storage
        async with contextlib.AsyncExitStack() as stack:
            await stack.enter_async_context(storage.transaction(owner="a1"))
            await stack.enter_async_context(storage.transaction(owner="a1"))
            with self.assertRaises(AuthTransactionError):
                await stack.enter_async_context(storage.transaction(owner="b2"))
