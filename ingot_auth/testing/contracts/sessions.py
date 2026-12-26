"""The contract of the storage of the sessions themselves."""

__all__ = ("AuthSessionsStorageContract", "create_session")

import dataclasses
import datetime
import typing as t
from unittest import mock

from ingot_auth.storages import (
    AuthClosedSessionQuery,
    AuthMonthlySlicing,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
    AuthSessionRecord,
)

from .base import BaseAuthContract
from .profiles import CONTEXT, NOW

MINUTE: t.Final = datetime.timedelta(minutes=1)
# the slice of NOW by the month
NOVEMBER: t.Final = "202611010000"


def create_session(
    session_uid: str = "s1",
    token_hash: str = "h1",
    uid: str = "a1",
    opened_at: datetime.datetime = NOW,
) -> AuthSessionRecord:
    """An open session, the values of its context one of each kind."""
    return AuthSessionRecord(
        uid=session_uid,
        profile_uid=uid,
        method="nickname",
        token_hash=token_hash,
        opened_at=opened_at,
        seen_at=opened_at,
        context=CONTEXT,
    )


class AuthSessionsStorageContract(BaseAuthContract):
    """
    The sessions of a storage: found open by the hash of the token, and by the
    uid of their profile; closed, moved into the slice of their closing.
    """

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        # the slicing of the consumer is its own: the contract takes a month
        closed = type(self.project.auth.storage.sessions.closed)
        self.enterContext(mock.patch.object(closed, "slicing", AuthMonthlySlicing()))

    async def test_an_open_session_is_found_as_opened(self) -> None:
        sessions = self.project.auth.storage.sessions
        session = create_session()
        await sessions.open(session)
        await sessions.open(create_session("s2", "h2"))
        self.assertEqual(await sessions.find("h1"), session)

    async def test_an_unknown_hash_is_not_found(self) -> None:
        await self.project.auth.storage.sessions.open(create_session())
        with self.assertRaises(AuthSessionNotFoundError):
            await self.project.auth.storage.sessions.find("h2")

    async def test_a_closed_session_is_not_found(self) -> None:
        sessions = self.project.auth.storage.sessions
        await sessions.open(create_session())
        await sessions.open(create_session("s2", "h2"))
        closed_at = NOW + datetime.timedelta(hours=1)
        await sessions.close(
            create_session(), AuthSessionCloseReason.EXPIRED_ABSOLUTE, closed_at
        )
        with self.assertRaises(AuthSessionNotFoundError):
            await sessions.find("h1")
        self.assertEqual((await sessions.find("h2")).uid, "s2")

    async def test_the_open_sessions_of_a_profile_come_in_any_order(self) -> None:
        sessions = self.project.auth.storage.sessions
        later = NOW + datetime.timedelta(hours=1)
        first = create_session("s3", "h3")
        second = create_session("s1", "h1", opened_at=later)
        for session in (second, create_session("s2", "h2", uid="b2"), first):
            await sessions.open(session)
        await sessions.open(create_session("s4", "h4"))
        await sessions.close(
            create_session("s4", "h4"), AuthSessionCloseReason.SIGNED_OUT, later
        )
        self.assertCountEqual(await sessions.get_open("a1"), (first, second))
        self.assertEqual(await sessions.get_open("c3"), ())

    async def test_a_closed_session_moves_to_the_slice_of_its_closing(self) -> None:
        sessions = self.project.auth.storage.sessions
        later = NOW + datetime.timedelta(hours=1)
        first = create_session("s3", "h3")
        second = create_session("s1", "h1", opened_at=later)
        for session in (second, create_session("s2", "h2", uid="b2"), first):
            await sessions.open(session)
        await sessions.close(first, AuthSessionCloseReason.REVOKED, later)
        await sessions.close(
            second, AuthSessionCloseReason.EXPIRED_IDLE, later + MINUTE
        )
        closed = dataclasses.replace(
            first, closed_at=later, close_reason=AuthSessionCloseReason.REVOKED
        )
        expired = dataclasses.replace(
            second,
            closed_at=later + MINUTE,
            close_reason=AuthSessionCloseReason.EXPIRED_IDLE,
        )
        self.assertEqual(await sessions.get_open("a1"), ())
        for query, found in (
            (AuthClosedSessionQuery(profile_uid="a1"), (expired, closed)),
            (AuthClosedSessionQuery(profile_uid="a1", limit=1), (expired,)),
            (AuthClosedSessionQuery(), (expired, closed)),
            (AuthClosedSessionQuery(profile_uid="c3"), ()),
        ):
            with self.subTest(query=query):
                self.assertEqual(await sessions.closed.find(NOVEMBER, query), found)
        (kept,) = [s for s in await sessions.closed.get_slices() if s.uid == NOVEMBER]
        self.assertEqual(kept.count, 2)

    async def test_a_closing_rolled_back_leaves_the_session_open(self) -> None:
        storage = self.project.auth.storage
        await storage.sessions.open(create_session())
        await storage.sessions.closed.prepare(NOW)  # as begin() for now
        with self.assertRaises(LookupError):
            async with storage.transaction(owner="a1"):
                await storage.sessions.close(
                    create_session(), AuthSessionCloseReason.SIGNED_OUT, NOW
                )
                raise LookupError("rolled back")
        self.assertEqual((await storage.sessions.find("h1")).uid, "s1")
        query = AuthClosedSessionQuery()
        self.assertEqual(await storage.sessions.closed.find(NOVEMBER, query), ())

    async def test_a_closing_failing_midway_leaves_the_session_open(self) -> None:
        # in a transaction of its own: taken from the open ones, not archived
        sessions = self.project.auth.storage.sessions
        await sessions.open(create_session())
        with (
            mock.patch.object(
                type(sessions.closed), "_append", side_effect=OSError("gone")
            ),
            self.assertRaises(OSError),
        ):
            await sessions.close(
                create_session(), AuthSessionCloseReason.SIGNED_OUT, NOW
            )
        self.assertEqual(await sessions.find("h1"), create_session())

    async def test_an_open_session_is_found_as_seen(self) -> None:
        sessions = self.project.auth.storage.sessions
        await sessions.open(create_session())
        await sessions.open(create_session("s2", "h2"))
        seen_at = NOW + datetime.timedelta(hours=1)
        await sessions.touch("s1", seen_at)
        self.assertEqual((await sessions.find("h1")).seen_at, seen_at)
        self.assertEqual((await sessions.get_open("a1"))[0].seen_at, seen_at)
        self.assertEqual((await sessions.find("h2")).seen_at, NOW)

    async def test_a_closed_session_is_not_seen(self) -> None:
        sessions = self.project.auth.storage.sessions
        await sessions.open(create_session())
        await sessions.close(create_session(), AuthSessionCloseReason.SIGNED_OUT, NOW)
        for session_uid in ("s1", "s2"):
            with self.assertRaises(AuthSessionNotFoundError) as error:
                await sessions.touch(session_uid, NOW)
            self.assertIn(session_uid, str(error.exception))

    async def test_a_session_is_closed_once(self) -> None:
        sessions = self.project.auth.storage.sessions
        await sessions.open(create_session())
        reason = AuthSessionCloseReason.EXPIRED_ABSOLUTE
        await sessions.close(create_session(), reason, NOW)
        for session_uid in ("s1", "s2"):
            with self.assertRaises(AuthSessionNotFoundError) as error:
                await sessions.close(create_session(session_uid, "h9"), reason, NOW)
            self.assertIn(session_uid, str(error.exception))

    async def test_the_open_sessions_of_all_come_in_pages_by_uid(self) -> None:
        sessions = self.project.auth.storage.sessions
        opened = [
            create_session(f"s{n}", f"h{n}", uid=uid)
            for n, uid in ((4, "a1"), (2, "b2"), (5, "a1"), (1, "c3"), (3, "b2"))
        ]
        for session in opened:
            await sessions.open(session)
        await sessions.close(
            create_session("s3", "h3", uid="b2"), AuthSessionCloseReason.SIGNED_OUT, NOW
        )
        first = await sessions.get_all_open(None, 2)
        self.assertEqual([s.uid for s in first], ["s1", "s2"])
        self.assertEqual(first[0], opened[3])
        second = await sessions.get_all_open("s2", 2)
        self.assertEqual([s.uid for s in second], ["s4", "s5"])
        self.assertEqual(await sessions.get_all_open("s5", 2), ())
