"""The sessions over gRPC: the own, those of a profile, the sign-out, the sweep."""

import datetime
from unittest import mock

import grpc

from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.api.methods.password.v1 import password_pb2
from ingot_auth.api.sessions.slices.v1 import slices_pb2
from ingot_auth.api.sessions.v1 import sessions_pb2
from ingot_auth.api.sign_out.v1 import sign_out_pb2
from ingot_auth.contrib.transports.grpcio.sessions.sessions import CLOSE_REASONS
from ingot_auth.sessions import AuthSessionsUnit
from ingot_auth.storages import AuthSessionCloseReason, AuthSessionRecord

from .fixtures import PASSWORD, GrpcTestCase

NOW = datetime.datetime(2026, 11, 9, tzinfo=datetime.UTC)
MINUTE = datetime.timedelta(minutes=1)
NOVEMBER = "202611010000"
ADMINS = "auth.sessions.grp_admins"
IP = attrs_pb2.AttrValue(name="ip", str_value="127.0.0.1")


def close(uid: str, profile_uid: str, minutes: int) -> AuthSessionRecord:
    """A session closed, each of its times another."""
    return AuthSessionRecord(
        uid=uid,
        profile_uid=profile_uid,
        method="nickname",
        token_hash=f"hash-{uid}",
        opened_at=NOW - 2 * MINUTE,
        seen_at=NOW - MINUTE,
        closed_at=NOW + minutes * MINUTE,
        close_reason=AuthSessionCloseReason.EXPIRED_IDLE,
        context={"device": "iPhone"},
    )


class SessionsTestCase(GrpcTestCase):
    async def test_a_sign_out_closes_the_session_and_is_safe_to_retry(self) -> None:
        client = await self.connect()
        alice = await self.add_user("alice")
        expired = await self.sign_in("alice")
        sign_out = client.auth_sign_out.SignOut
        request = sign_out_pb2.SignOutRequest()
        await sign_out(request, metadata=alice.bearer)
        listing = sessions_pb2.ListOwnSessionsRequest()
        await self.assert_refused(
            client.auth_sessions.ListOwnSessions(listing, metadata=alice.bearer),
            grpc.StatusCode.UNAUTHENTICATED,
            "SESSION_NOT_FOUND",
        )
        # closed, unknown or none, it signs out of nothing and tells nothing
        for metadata in (alice.bearer, [("authorization", "Bearer unknown")], []):
            with self.subTest(metadata=metadata):
                await sign_out(request, metadata=metadata)
        later = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=31)
        with mock.patch.object(AuthSessionsUnit, "_get_now", return_value=later):
            await sign_out(request, metadata=expired)

    async def test_a_user_lists_and_revokes_its_own_sessions(self) -> None:
        client = await self.connect()
        laptop = await self.add_user("alice")
        phone, tablet = [await self.sign_in("alice") for _ in range(2)]
        sessions = client.auth_sessions
        # the phone, seen a minute after it signed in
        opened = {
            session.uid: session
            for session in await self.project.auth.storage.sessions.get_open(laptop.uid)
        }
        token = phone[0][1].removeprefix("Bearer ")
        phone_uid = (await self.project.auth.sessions.authenticate(token)).session_uid
        seen_at = opened[phone_uid].opened_at + MINUTE
        await self.project.auth.storage.sessions.touch(phone_uid, seen_at)
        listed = await sessions.ListOwnSessions(
            sessions_pb2.ListOwnSessionsRequest(), metadata=laptop.bearer
        )
        own = {session.uid: session for session in listed.sessions}
        self.assertEqual(set(own), set(opened))
        self.assertEqual([s.is_current for s in own.values()].count(True), 1)
        lost = own[phone_uid]
        self.assertEqual((lost.is_current, list(lost.context)), (False, [IP]))
        self.assertEqual(
            (
                lost.opened_at.ToDatetime(tzinfo=datetime.UTC),
                lost.seen_at.ToDatetime(tzinfo=datetime.UTC),
            ),
            (opened[phone_uid].opened_at, seen_at),
        )
        revoke = sessions_pb2.RevokeOwnSessionRequest(session_uid=phone_uid)
        await sessions.RevokeOwnSession(revoke, metadata=laptop.bearer)
        await self.assert_refused(
            sessions.RevokeOwnSession(revoke, metadata=laptop.bearer),
            grpc.StatusCode.NOT_FOUND,
            "OWN_SESSION_NOT_FOUND",
            {"session_uid": phone_uid},
        )
        others = await sessions.RevokeOtherSessions(
            sessions_pb2.RevokeOtherSessionsRequest(), metadata=laptop.bearer
        )
        self.assertEqual(others.count, 1)
        for gone in (phone, tablet):
            await self.assert_refused(
                sessions.ListOwnSessions(
                    sessions_pb2.ListOwnSessionsRequest(), metadata=gone
                ),
                grpc.StatusCode.UNAUTHENTICATED,
                "SESSION_NOT_FOUND",
            )

    async def test_the_password_changes_by_the_old_one_alone(self) -> None:
        client = await self.connect()
        alice = await self.add_user("alice")
        await self.sign_in("alice")
        new = "another horse battery staple"
        change = client.auth_methods_password.ChangeOwnPassword
        await self.assert_refused(
            change(
                password_pb2.ChangeOwnPasswordRequest(
                    old_password="wrong", new_password=new
                ),
                metadata=alice.bearer,
            ),
            grpc.StatusCode.PERMISSION_DENIED,
            "PASSWORD_REFUSED",
        )
        changed = await change(
            password_pb2.ChangeOwnPasswordRequest(
                old_password=PASSWORD, new_password=new
            ),
            metadata=alice.bearer,
        )
        self.assertEqual(changed.revoked_count, 1)
        await self.sign_in("alice", new)

    async def test_an_admin_lists_and_revokes_the_sessions_of_a_profile(self) -> None:
        client = await self.connect()
        alice = await self.add_user("alice")
        await self.sign_in("alice")  # another device
        eve = await self.add_user("eve", ADMINS)
        sessions = client.auth_sessions
        listing = sessions_pb2.ListSessionsRequest(profile_uid=alice.uid)
        await self.assert_refused(
            sessions.ListSessions(listing, metadata=alice.bearer),
            grpc.StatusCode.PERMISSION_DENIED,
            "PERMISSION_DENIED",
        )
        listed = await sessions.ListSessions(listing, metadata=eve.bearer)
        kept = await self.project.auth.storage.sessions.get_open(alice.uid)
        self.assertEqual({s.uid for s in listed.sessions}, {s.uid for s in kept})
        for session in listed.sessions:
            self.assertEqual(
                (session.profile_uid, session.method, list(session.context)),
                (alice.uid, "nickname", [IP]),
            )
            # open, it has neither
            self.assertFalse(session.HasField("closed_at"))
            self.assertEqual(
                session.close_reason, sessions_pb2.CLOSE_REASON_UNSPECIFIED
            )
        revoked = await sessions.RevokeSessions(
            sessions_pb2.RevokeSessionsRequest(profile_uid=alice.uid),
            metadata=eve.bearer,
        )
        self.assertEqual(revoked.count, 2)

    async def test_an_admin_reads_the_closed_sessions_by_its_filters(self) -> None:
        client = await self.connect()
        eve = await self.add_user("eve", ADMINS)
        closed_unit = self.project.auth.storage.sessions.closed
        for record in (
            close("s1", "a1", 1),
            close("s2", "b2", 2),
            close("s3", "a1", 3),
        ):
            await closed_unit.append(NOW, record)
        for changes, uids in (
            ({}, ["s3", "s2", "s1"]),
            ({"profile_uid": "a1"}, ["s3", "s1"]),
            ({"limit": 2}, ["s3", "s2"]),
        ):
            with self.subTest(changes):
                request = sessions_pb2.ListClosedSessionsRequest(slice_uid=NOVEMBER)
                request.MergeFrom(sessions_pb2.ListClosedSessionsRequest(**changes))
                listed = await client.auth_sessions.ListClosedSessions(
                    request, metadata=eve.bearer
                )
                self.assertEqual([s.uid for s in listed.sessions], uids)
        message = sessions_pb2.SessionRecord(
            uid="s1",
            profile_uid="a1",
            method="nickname",
            close_reason=sessions_pb2.CLOSE_REASON_EXPIRED_IDLE,
            context=[attrs_pb2.AttrValue(name="device", str_value="iPhone")],
        )
        message.opened_at.FromDatetime(NOW - 2 * MINUTE)
        message.seen_at.FromDatetime(NOW - MINUTE)
        message.closed_at.FromDatetime(NOW + MINUTE)
        everyone = await client.auth_sessions.ListClosedSessions(
            sessions_pb2.ListClosedSessionsRequest(slice_uid=NOVEMBER),
            metadata=eve.bearer,
        )
        self.assertEqual(everyone.sessions[-1], message)

    async def test_the_slices_of_the_closed_sessions_are_listed_and_deleted(
        self,
    ) -> None:
        client = await self.connect()
        eve = await self.add_user("eve", ADMINS, "app.grp_admins")
        await self.project.auth.storage.sessions.closed.append(
            NOW, close("s1", "a1", 1)
        )
        slices = client.auth_session_slices
        november = slices_pb2.Slice(
            uid=NOVEMBER, count=1, location="auth_sessions_closed"
        )
        november.since.FromDatetime(datetime.datetime(2026, 11, 1))
        november.until.FromDatetime(datetime.datetime(2026, 12, 1))
        listed = await slices.ListSlices(
            slices_pb2.ListSlicesRequest(), metadata=eve.bearer
        )
        (kept,) = [kept for kept in listed.slices if kept.uid == NOVEMBER]
        november.location = kept.location
        self.assertTrue(kept.location)
        self.assertEqual(kept, november)
        deleted = await slices.DeleteSlice(
            slices_pb2.DeleteSliceRequest(slice_uid=NOVEMBER), metadata=eve.bearer
        )
        self.assertEqual(deleted.slice, november)

    async def test_an_admin_sweeps_the_expired_sessions(self) -> None:
        client = await self.connect()
        await self.add_user("alice")
        await self.sign_up("eve", ADMINS)
        later = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=31)
        with mock.patch.object(AuthSessionsUnit, "_get_now", return_value=later):
            eve = await self.sign_in("eve")
            swept = await client.auth_sessions.SweepSessions(
                sessions_pb2.SweepSessionsRequest(), metadata=eve
            )
        self.assertEqual(swept.count, 1)

    def test_every_close_reason_is_told_by_its_name(self) -> None:
        self.assertEqual(
            {
                reason: sessions_pb2.CloseReason.Name(message)
                for reason, message in CLOSE_REASONS.items()
            },
            {
                reason: f"CLOSE_REASON_{reason.value.upper()}"
                for reason in AuthSessionCloseReason
            },
        )
