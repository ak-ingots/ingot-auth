"""The sessions over gRPC: the own, those of a profile, the sign-out, the sweep."""

import datetime
from unittest import mock

import grpc
from ingot_grpcio.grpc.errors import GrpcError

from ingot_auth.contrib.transports.grpcio.sessions.sessions import CLOSE_REASONS
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.api.methods.password.v1 import password_pb2
from ingot_auth.api.sign_out.v1 import sign_out_pb2
from ingot_auth.api.sessions.slices.v1 import slices_pb2 as sessions_slices_pb2
from ingot_auth.api.sessions.v1 import sessions_pb2
from ingot_auth.sessions import (
    AuthSessionsUnit,
)
from ingot_auth.storages import (
    AuthMembership,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
)


from .fixtures import GrpcTestCase, TstNicknameProject


class SessionsTestCase(GrpcTestCase):
    async def test_a_caller_signs_out_by_its_service(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        await nickname.SignUp(
            nickname_pb2.SignUpRequest(
                nickname="Alice", password="correct horse battery staple"
            )
        )
        signed_in = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(
                    nickname="alice", password="correct horse battery staple"
                )
            )
        ).result.signed_in
        bearer = [("authorization", f"Bearer {signed_in.token}")]
        request = sign_out_pb2.SignOutRequest()
        await client.auth_sign_out.SignOut(request, metadata=bearer)
        with self.assertRaises(AuthSessionNotFoundError):
            await self.project.auth.sessions.authenticate(signed_in.token)
        # a token closed, unknown or none signs out of nothing: a client retries
        for metadata in (bearer, [("authorization", "Bearer unknown")], []):
            with self.subTest(metadata=metadata):
                await client.auth_sign_out.SignOut(request, metadata=metadata)

    async def test_a_user_lists_and_revokes_its_sessions_by_its_service(
        self,
    ) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        await nickname.SignUp(
            nickname_pb2.SignUpRequest(
                nickname="Alice", password="correct horse battery staple"
            )
        )
        sign_in = nickname_pb2.SignInRequest(
            nickname="alice", password="correct horse battery staple"
        )
        phone, laptop = [
            (await nickname.SignIn(sign_in)).result.signed_in for _ in range(2)
        ]
        bearer = [("authorization", f"Bearer {laptop.token}")]
        sessions = client.auth_sessions
        own = (
            await sessions.ListOwnSessions(
                sessions_pb2.ListOwnSessionsRequest(), metadata=bearer
            )
        ).sessions
        self.assertEqual(
            [(s.uid, s.is_current) for s in own],
            [(phone.session_uid, False), (laptop.session_uid, True)],
        )
        self.assertTrue(own[0].opened_at.seconds and own[0].seen_at.seconds)
        lost = sessions_pb2.RevokeOwnSessionRequest(session_uid=phone.session_uid)
        await sessions.RevokeOwnSession(lost, metadata=bearer)
        with self.assertRaises(GrpcError) as error:
            await sessions.RevokeOwnSession(lost, metadata=bearer)
        self.assertEqual(
            (error.exception.code, error.exception.reason, error.exception.metadata),
            (
                grpc.StatusCode.NOT_FOUND,
                "OWN_SESSION_NOT_FOUND",
                {"session_uid": phone.session_uid},
            ),
        )
        others = await sessions.RevokeOtherSessions(
            sessions_pb2.RevokeOtherSessionsRequest(), metadata=bearer
        )
        self.assertEqual(others.count, 0)

    async def test_an_operator_reads_the_record_of_a_profile(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        uids, tokens = [], []
        for name in ("Alice", "Eve"):
            uids.append(
                (
                    await nickname.SignUp(
                        nickname_pb2.SignUpRequest(
                            nickname=name, password="pass word pass word"
                        )
                    )
                ).result.signed_up.uid
            )
            tokens.append(
                (
                    await nickname.SignIn(
                        nickname_pb2.SignInRequest(
                            nickname=name, password="pass word pass word"
                        )
                    )
                ).result.signed_in.token
            )
        alice, eve = uids
        await client.auth_sign_out.SignOut(
            sign_out_pb2.SignOutRequest(),
            metadata=[("authorization", f"Bearer {tokens[0]}")],
        )
        await self.project.auth.storage.access.members.add(
            AuthMembership(group="auth.sessions.grp_admins", profile_uid=eve)
        )
        record = (
            await client.auth_sessions.ListClosedSessions(
                sessions_pb2.ListClosedSessionsRequest(profile_uid=alice),
                metadata=[("authorization", f"Bearer {tokens[1]}")],
            )
        ).sessions
        self.assertEqual(
            [(s.profile_uid, s.method, s.close_reason) for s in record],
            [(alice, "nickname", sessions_pb2.CLOSE_REASON_SIGNED_OUT)],
        )
        self.assertTrue(record[0].HasField("closed_at"))
        slices = (
            await client.auth_session_slices.ListSlices(
                sessions_slices_pb2.ListSlicesRequest(),
                metadata=[("authorization", f"Bearer {tokens[1]}")],
            )
        ).slices
        (current,) = slices
        self.assertEqual(current.count, 1)
        self.assertTrue(current.HasField("since") and current.HasField("until"))
        # an open one has no time, reason nor closer
        open_only = (
            await client.auth_sessions.ListSessions(
                sessions_pb2.ListSessionsRequest(profile_uid=eve),
                metadata=[("authorization", f"Bearer {tokens[1]}")],
            )
        ).sessions
        self.assertEqual(
            [s.close_reason for s in open_only],
            [sessions_pb2.CLOSE_REASON_UNSPECIFIED],
        )
        self.assertFalse(open_only[0].HasField("closed_at"))

    async def test_a_user_changes_its_password_by_its_token(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        old, new = "correct horse battery staple", "another horse battery staple"
        await nickname.SignUp(
            nickname_pb2.SignUpRequest(nickname="alice", password=old)
        )
        phone, laptop = [
            [
                (
                    "authorization",
                    "Bearer "
                    + (
                        await nickname.SignIn(
                            nickname_pb2.SignInRequest(nickname="alice", password=old)
                        )
                    ).result.signed_in.token,
                )
            ]
            for _ in range(2)
        ]
        password = client.auth_methods_password
        with self.assertRaises(GrpcError) as error:
            await password.ChangePassword(
                password_pb2.ChangePasswordRequest(
                    old_password="wrong", new_password=new
                ),
                metadata=laptop,
            )
        self.assertEqual(
            (error.exception.code, error.exception.reason),
            (grpc.StatusCode.PERMISSION_DENIED, "PASSWORD_REFUSED"),
        )
        changed = await password.ChangePassword(
            password_pb2.ChangePasswordRequest(old_password=old, new_password=new),
            metadata=laptop,
        )
        self.assertEqual(changed.revoked_count, 1)
        with self.assertRaises(GrpcError) as error:
            await client.auth_sessions.ListOwnSessions(
                sessions_pb2.ListOwnSessionsRequest(), metadata=phone
            )
        self.assertEqual(error.exception.code, grpc.StatusCode.UNAUTHENTICATED)
        signed_in = await nickname.SignIn(
            nickname_pb2.SignInRequest(nickname="alice", password=new)
        )
        self.assertTrue(signed_in.result.signed_in.token)

    async def test_an_operator_revokes_every_session_of_a_profile(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        alice, eve = [
            (
                await nickname.SignUp(
                    nickname_pb2.SignUpRequest(
                        nickname=name, password="pass word pass word"
                    )
                )
            ).result.signed_up.uid
            for name in ("Alice", "Eve")
        ]
        tokens = []
        for name in ("Alice", "Alice", "Eve"):  # Alice on two devices
            tokens.append(
                (
                    await nickname.SignIn(
                        nickname_pb2.SignInRequest(
                            nickname=name, password="pass word pass word"
                        )
                    )
                ).result.signed_in.token
            )
        await self.project.auth.storage.access.members.add(
            AuthMembership(group="auth.sessions.grp_admins", profile_uid=eve)
        )
        revoked = await client.auth_sessions.RevokeSessions(
            sessions_pb2.RevokeSessionsRequest(profile_uid=alice),
            metadata=[("authorization", f"Bearer {tokens[2]}")],
        )
        self.assertEqual(revoked.count, 2)
        with self.assertRaises(GrpcError) as raised:
            await client.auth_sessions.ListOwnSessions(
                sessions_pb2.ListOwnSessionsRequest(),
                metadata=[("authorization", f"Bearer {tokens[0]}")],
            )
        self.assertEqual(raised.exception.code, grpc.StatusCode.UNAUTHENTICATED)

    async def test_an_operator_sweeps_the_expired_sessions(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        _, eve = [
            (
                await nickname.SignUp(
                    nickname_pb2.SignUpRequest(
                        nickname=name, password="pass word pass word"
                    )
                )
            ).result.signed_up.uid
            for name in ("Alice", "Eve")
        ]
        await self.project.auth.storage.access.members.add(
            AuthMembership(group="auth.sessions.grp_admins", profile_uid=eve)
        )
        await nickname.SignIn(
            nickname_pb2.SignInRequest(nickname="Alice", password="pass word pass word")
        )
        later = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=31)
        with mock.patch.object(AuthSessionsUnit, "_get_now", return_value=later):
            token = (
                await nickname.SignIn(
                    nickname_pb2.SignInRequest(
                        nickname="Eve", password="pass word pass word"
                    )
                )
            ).result.signed_in.token
            swept = await client.auth_sessions.SweepSessions(
                sessions_pb2.SweepSessionsRequest(),
                metadata=[("authorization", f"Bearer {token}")],
            )
        self.assertEqual(swept.count, 1)

    async def test_every_close_reason_has_its_message(self) -> None:
        self.assertEqual(set(CLOSE_REASONS), set(AuthSessionCloseReason))
