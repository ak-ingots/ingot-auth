"""The contract of the transactions of a storage, over all its storages."""

__all__ = ("AuthStorageTransactionsContract",)

import asyncio
import contextlib
import datetime
import typing as t

from ingot_auth.storages import (
    AuthIdentity,
    AuthIdentityConflictError,
    AuthMembership,
    AuthProfile,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
    AuthSessionRecord,
    AuthSignUpRecord,
    AuthSignUpRecordNotFoundError,
    AuthTransactionError,
    AuthWriteConflictError,
)

from .activities import create_record
from .base import BaseAuthContract
from .profiles import CONTEXT, NOW
from .sessions import create_session

if t.TYPE_CHECKING:
    from collections.abc import Awaitable

ALICE: t.Final = AuthIdentity(kind="nickname", value="alice", profile_uid="a1")
ADMIN: t.Final = AuthMembership(group="admins", profile_uid="a1")
EDITOR: t.Final = AuthMembership(group="editors", profile_uid="a1")
LEVEL: t.Final = "app.level"
# in seconds: a write out of the transaction waits for its end, a deadlock
TIMEOUT: t.Final = 20


class AuthStorageTransactionsContract(BaseAuthContract):
    """
    The transactions of a storage: they span its storages, what they write
    read in them, kept or undone as a whole; each of one owner, whose data
    alone it writes, the global data aside (ADR 0021).
    """

    async def prepare(self) -> None:
        """A profile, a1, with something in every storage to change."""
        storage_unit = self.project.auth.storage
        await storage_unit.profiles.create(AuthProfile(uid="a1", created_at=NOW))
        await storage_unit.profiles.set_attr_value("a1", LEVEL, 1)
        await storage_unit.profiles.secrets.put("a1", "hash-1")
        await storage_unit.profiles.pins.put("a1", "pin-1")
        await storage_unit.access.members.add(ADMIN)
        await storage_unit.sessions.open(create_session("s1", "h1"))
        await storage_unit.sessions.open(create_session("s2", "h2"))
        for archive_unit in (storage_unit.activities, storage_unit.sessions.closed):
            await archive_unit.prepare(NOW)  # a slice outlives a rollback

    async def write(self) -> None:
        """A write of every storage, of the data of a1 and its identity."""
        storage_unit = self.project.auth.storage
        later = NOW + datetime.timedelta(minutes=1)
        await storage_unit.profiles.set_attr_value("a1", LEVEL, 2)
        await storage_unit.profiles.secrets.replace("a1", "hash-1", "hash-2")
        await storage_unit.profiles.pins.put("a1", "pin-2")
        await storage_unit.profiles.pins.add_failure("a1")
        await storage_unit.profiles.identities.create(ALICE)
        await storage_unit.access.members.add(EDITOR)
        await storage_unit.access.members.remove(ADMIN)
        await storage_unit.sessions.touch("s1", later)
        await storage_unit.sessions.close(
            create_session("s2", "h2"), AuthSessionCloseReason.REVOKED, later
        )
        await storage_unit.sessions.open(create_session("s3", "h3"))
        await storage_unit.sign_up.records.add(
            AuthSignUpRecord(
                uid="a1", method="testing", signed_up_at=NOW, context=CONTEXT
            )
        )
        await storage_unit.activities.append(NOW, create_record())

    async def read(self) -> dict[str, object]:
        """What :meth:`write` changes, each by its storage."""
        storage_unit = self.project.auth.storage
        secrets = await storage_unit.profiles.get_secrets("a1")
        sessions = await storage_unit.sessions.get_open("a1")
        try:
            sign_up = (await storage_unit.sign_up.records.get("a1")).method
        except AuthSignUpRecordNotFoundError:
            sign_up = None
        slices = {
            archive_unit.full_name: [
                kept.count
                for kept in await archive_unit.get_slices()
                if kept.since <= NOW
            ]
            for archive_unit in (storage_unit.activities, storage_unit.sessions.closed)
        }
        return {
            "attrs": await storage_unit.profiles.get_attr_values("a1", {LEVEL: int}),
            "password": secrets.password,
            "pin": secrets.pin,
            "identities": await storage_unit.profiles.identities.get_of("a1"),
            "groups": await storage_unit.access.members.get_groups("a1"),
            "sessions": sorted(session.uid for session in sessions),
            "seen": {s.seen_at for s in sessions if s.uid == "s1"},
            "sign_up": sign_up,
            **slices,
        }

    async def test_a_block_is_committed_whole_and_reads_what_it_wrote(self) -> None:
        await self.prepare()
        before = await self.read()
        async with asyncio.timeout(TIMEOUT):
            async with self.project.auth.storage.transaction(owner="a1"):
                await self.write()
                written = await self.read()
        self.assertEqual(await self.read(), written)
        for name, value in before.items():
            self.assertNotEqual(written[name], value, name)

    async def test_a_block_raising_undoes_the_whole_of_it(self) -> None:
        await self.prepare()
        before = await self.read()
        # a cancellation too, of a request its client gave up
        for error_cls in (LookupError, asyncio.CancelledError):
            with self.subTest(error=error_cls.__name__):
                with self.assertRaises(error_cls):
                    async with asyncio.timeout(TIMEOUT):
                        async with self.project.auth.storage.transaction(owner="a1"):
                            await self.write()
                            raise error_cls
                self.assertEqual(await self.read(), before)

    async def test_a_transaction_begun_is_committed_or_rolled_back(self) -> None:
        storage_unit = self.project.auth.storage
        secrets = storage_unit.profiles.secrets
        await storage_unit.begin(owner="a1")
        await secrets.put("a1", "hash-1")
        await storage_unit.commit()
        self.assertIsNone(storage_unit.get_transaction())
        await secrets.put("b2", "hash-3")  # out of it, any owner
        await storage_unit.begin(owner="a1")
        await secrets.put("a1", "hash-2")
        await storage_unit.rollback()
        self.assertIsNone(storage_unit.get_transaction())
        await secrets.put("b2", "hash-4")
        self.assertEqual(await secrets.get("a1"), "hash-1")

    async def test_a_block_inside_another_is_the_other(self) -> None:
        storage_unit = self.project.auth.storage
        await storage_unit.profiles.secrets.put("a1", "hash-1")
        with self.assertRaises(LookupError):
            async with storage_unit.transaction(owner="a1"):
                async with storage_unit.transaction(owner="a1"):
                    await storage_unit.profiles.secrets.put("a1", "hash-2")
                self.assertIsNotNone(storage_unit.get_transaction())
                raise LookupError
        self.assertEqual(await storage_unit.profiles.secrets.get("a1"), "hash-1")

    async def test_of_two_binding_an_identifier_at_once_one_is_refused(self) -> None:
        storage_unit = self.project.auth.storage
        await self.prepare()

        async def bind(kind: str, uid: str) -> None:
            async with storage_unit.transaction(owner=uid):
                await storage_unit.profiles.create(AuthProfile(uid=uid, created_at=NOW))
                await storage_unit.profiles.identities.create(
                    AuthIdentity(kind=kind, value="same", profile_uid=uid)
                )

        for number in range(5):
            kind = f"kind-{number}"
            outcomes = await asyncio.gather(
                bind(kind, f"x{number}"),
                bind(kind, f"y{number}"),
                return_exceptions=True,
            )
            self.assertCountEqual(
                [type(outcome) for outcome in outcomes],
                [type(None), AuthIdentityConflictError],
            )

    async def test_of_two_closing_a_session_at_once_one_does(self) -> None:
        storage_unit = self.project.auth.storage
        await self.prepare()

        async def close(session: AuthSessionRecord) -> None:
            async with storage_unit.transaction(owner="a1"):
                await storage_unit.sessions.close(
                    session, AuthSessionCloseReason.REVOKED, NOW
                )

        for number in range(5):
            session = create_session(f"at-once-{number}", f"at-once-{number}")
            await storage_unit.sessions.open(session)
            outcomes = await asyncio.gather(
                close(session), close(session), return_exceptions=True
            )
            self.assertCountEqual(
                [type(outcome) for outcome in outcomes],
                [type(None), AuthSessionNotFoundError],
            )

    async def test_a_profile_is_of_one_transaction_at_a_time(self) -> None:
        """Another one waits for it, or is refused; that of another does not."""
        storage_unit = self.project.auth.storage
        await self.prepare()
        await storage_unit.profiles.create(AuthProfile(uid="b2", created_at=NOW))
        taken, go = asyncio.Event(), asyncio.Event()

        async def hold() -> None:
            async with storage_unit.transaction(owner="a1"):
                taken.set()
                await go.wait()
                await storage_unit.profiles.secrets.put("a1", "hash-2")

        async def read(owner: str) -> str:
            async with storage_unit.transaction(owner=owner):
                return await storage_unit.profiles.secrets.get("a1")

        async with asyncio.timeout(TIMEOUT), asyncio.TaskGroup() as tasks:
            tasks.create_task(hold())
            await taken.wait()
            self.assertEqual(await read("b2"), "hash-1")
            with self.assertRaises(AuthWriteConflictError):
                await read("a1")
            waiting = tasks.create_task(read("a1"))
            await asyncio.sleep(0)
            go.set()
        self.assertEqual(waiting.result(), "hash-2")
        # freed by a rollback too
        with self.assertRaises(LookupError):
            async with storage_unit.transaction(owner="a1"):
                raise LookupError
        self.assertEqual(await read("a1"), "hash-2")

    async def test_a_transaction_begins_with_the_slices_of_now(self) -> None:
        storage_unit = self.project.auth.storage
        async with storage_unit.transaction(owner=None):
            pass
        now = datetime.datetime.now(datetime.UTC)
        for archive_unit in (storage_unit.activities, storage_unit.sessions.closed):
            with self.subTest(archive=archive_unit.full_name):
                slices = await archive_unit.get_slices()
                self.assertTrue(any(s.since <= now < s.until for s in slices))

    async def test_a_transaction_is_begun_once(self) -> None:
        storage_unit = self.project.auth.storage
        await storage_unit.begin(owner=None)
        with self.assertRaises(AuthTransactionError):
            await storage_unit.begin(owner=None)
        await storage_unit.rollback()

    async def test_none_is_ended_unless_begun(self) -> None:
        storage_unit = self.project.auth.storage
        for end in (storage_unit.commit, storage_unit.rollback):
            with self.assertRaises(AuthTransactionError):
                await end()

    def write_each(self) -> "dict[str, Awaitable[object]]":
        """Every write of the data of a1, one alone each."""
        storage_unit = self.project.auth.storage
        profiles_unit, members = storage_unit.profiles, storage_unit.access.members
        profile = AuthProfile(uid="a1", created_at=NOW)
        record = AuthSignUpRecord(
            uid="a1", method="testing", signed_up_at=NOW, context={}
        )
        return {
            "profiles.create": profiles_unit.create(profile),
            "profiles.set_attr_value": profiles_unit.set_attr_value("a1", LEVEL, 2),
            "secrets.put": profiles_unit.secrets.put("a1", "hash-2"),
            "secrets.replace": profiles_unit.secrets.replace("a1", "hash-1", "hash-2"),
            "pins.put": profiles_unit.pins.put("a1", "pin-2"),
            "pins.add_failure": profiles_unit.pins.add_failure("a1"),
            "pins.reset_failures": profiles_unit.pins.reset_failures("a1"),
            "pins.delete": profiles_unit.pins.delete("a1"),
            "members.add": members.add(EDITOR),
            "members.remove": members.remove(ADMIN),
            "sessions.open": storage_unit.sessions.open(create_session("s3", "h3")),
            "sessions.close": storage_unit.sessions.close(
                create_session("s1", "h1"), AuthSessionCloseReason.REVOKED, NOW
            ),
            "sign_up.records.add": storage_unit.sign_up.records.add(record),
        }

    async def test_a_transaction_writes_no_data_of_another_owner(self) -> None:
        await self.prepare()
        before = await self.read()
        for owner in ("b2", None):  # None: of the global data
            for name, write in self.write_each().items():
                with self.subTest(owner=owner, write=name):
                    with self.assertRaises(AuthTransactionError) as caught:
                        async with self.project.auth.storage.transaction(owner=owner):
                            await write
                    self.assertIn("'a1'", str(caught.exception))
        self.assertEqual(await self.read(), before)

    async def test_the_global_data_is_written_whatever_the_owner(self) -> None:
        # the identity of a sign-up, in the transaction of its profile
        storage_unit = self.project.auth.storage
        async with storage_unit.transaction(owner="b2"):
            await storage_unit.profiles.identities.create(ALICE)
        self.assertEqual(await storage_unit.profiles.identities.get_of("a1"), (ALICE,))

    async def test_a_block_inside_another_is_of_its_owner(self) -> None:
        storage_unit = self.project.auth.storage
        async with contextlib.AsyncExitStack() as stack:
            await stack.enter_async_context(storage_unit.transaction(owner="a1"))
            await stack.enter_async_context(storage_unit.transaction(owner="a1"))
            with self.assertRaises(AuthTransactionError):
                await stack.enter_async_context(storage_unit.transaction(owner="b2"))
