"""The flows of the methods over gRPC: the sign-up, the sign-in, their answers."""

import datetime
import decimal
import hashlib
import re
import typing as t

import grpc
from ingot_grpcio.grpc.errors import GrpcError
from ingot_mail.contrib.memory import MemoryMailer
from google.protobuf.timestamp_pb2 import Timestamp

from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.api.access.members.v1 import (
    members_pb2,
)
from ingot_auth.api.metadata.v1 import metadata_pb2
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.api.sign_in.v1 import sign_in_pb2
from ingot_auth.api.sign_up.v1 import sign_up_pb2
from ingot_auth.api.methods.email_code.v1 import email_code_pb2
from ingot_auth.api.methods.v1 import challenges_pb2
from ingot_auth.storages import (
    AuthAttrType,
    AuthMembership,
    AuthSessionAttr,
    AuthSessionAttrSource,
)


from .fixtures import (
    GrpcTestCase,
    TstEmailCodeAuthUnit,
    TstEmailCodeProject,
    TstForwardedProject,
    TstNicknameProject,
)


class FlowsTestCase(GrpcTestCase):
    async def test_a_nickname_signs_up_and_in_by_its_service(self) -> None:
        nickname = (await self.connect(TstNicknameProject)).auth_methods_nickname
        signed_up = (
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(
                    nickname="Alice", password="correct horse battery staple"
                )
            )
        ).result.signed_up
        signed_in = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(
                    nickname="alice", password="correct horse battery staple"
                )
            )
        ).result.signed_in
        caller = await self.project.auth.sessions.authenticate(signed_in.token)
        self.assertEqual(
            (caller.uid, caller.session_uid), (signed_up.uid, signed_in.session_uid)
        )

    async def test_the_values_of_the_attributes_go_with_the_flows(self) -> None:
        nickname = (await self.connect(TstNicknameProject)).auth_methods_nickname
        attrs = self.project.auth.storage.sessions.attrs
        for attr_uid, attr_type in enumerate(AuthAttrType, start=1):
            await attrs.create(
                AuthSessionAttr(
                    uid=attr_uid,
                    name=attr_type.value,
                    type=attr_type,
                    source=AuthSessionAttrSource.CLIENT,
                )
            )
        moment = datetime.datetime(2026, 11, 11, 12, 30, tzinfo=datetime.UTC)
        timestamp = Timestamp()
        timestamp.FromDatetime(moment)
        attr_values = [
            attrs_pb2.AttrValue(attr_uid=1, bool_value=True),
            attrs_pb2.AttrValue(attr_uid=2, int_value=7),
            attrs_pb2.AttrValue(attr_uid=3, decimal_value="1.50"),
            attrs_pb2.AttrValue(attr_uid=4, datetime_value=timestamp),
            attrs_pb2.AttrValue(attr_uid=5, str_value="iPhone"),
        ]
        expected = {1: True, 2: 7, 3: decimal.Decimal("1.50"), 4: moment, 5: "iPhone"}
        signed_up = (
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(
                    nickname="alice",
                    password="correct horse battery staple",
                    attr_values=attr_values,
                )
            )
        ).result.signed_up
        record = await self.project.auth.storage.sign_up.records.get(signed_up.uid)
        self.assertEqual(record.attr_values, expected)
        signed_in = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(
                    nickname="alice",
                    password="correct horse battery staple",
                    attr_values=attr_values,
                )
            )
        ).result.signed_in
        token_hash = hashlib.sha256(signed_in.token.encode()).hexdigest()
        session = await self.project.auth.storage.sessions.find(token_hash)
        self.assertEqual(session.attr_values, expected)

    async def create_ip_attr(self) -> None:
        await self.project.auth.storage.sessions.attrs.create(
            AuthSessionAttr(
                uid=1,
                name="ip",
                type=AuthAttrType.STR,
                source=AuthSessionAttrSource.TRANSPORT,
            )
        )

    async def test_the_ip_of_the_peer_goes_with_the_flows(self) -> None:
        nickname = (await self.connect(TstNicknameProject)).auth_methods_nickname
        await self.create_ip_attr()
        signed_up = (
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(
                    nickname="a", password="correct horse battery staple"
                )
            )
        ).result.signed_up
        record = await self.project.auth.storage.sign_up.records.get(signed_up.uid)
        self.assertEqual(record.attr_values, {1: "127.0.0.1"})
        signed_in = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(
                    nickname="a", password="correct horse battery staple"
                )
            )
        ).result.signed_in
        token_hash = hashlib.sha256(signed_in.token.encode()).hexdigest()
        session = await self.project.auth.storage.sessions.find(token_hash)
        self.assertEqual(session.attr_values, {1: "127.0.0.1"})

    async def test_an_application_binds_the_ip_to_the_header_of_its_proxy(
        self,
    ) -> None:
        nickname = (await self.connect(TstForwardedProject)).auth_methods_nickname
        await self.create_ip_attr()
        signed_up = (
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(
                    nickname="a", password="correct horse battery staple"
                ),
                metadata=(("x-forwarded-for", "203.0.113.7"),),
            )
        ).result.signed_up
        record = await self.project.auth.storage.sign_up.records.get(signed_up.uid)
        self.assertEqual(record.attr_values, {1: "203.0.113.7"})
        # no header, no value: nothing kept
        signed_in = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(
                    nickname="a", password="correct horse battery staple"
                )
            )
        ).result.signed_in
        token_hash = hashlib.sha256(signed_in.token.encode()).hexdigest()
        session = await self.project.auth.storage.sessions.find(token_hash)
        self.assertEqual(session.attr_values, {})

    async def test_the_flows_of_a_nickname_tell_their_errors(self) -> None:
        nickname = (await self.connect(TstNicknameProject)).auth_methods_nickname
        await nickname.SignUp(
            nickname_pb2.SignUpRequest(
                nickname="alice", password="correct horse battery staple"
            )
        )
        no_value = attrs_pb2.AttrValue(attr_uid=1)
        for call, code, reason, metadata in (
            (
                nickname.SignUp(
                    nickname_pb2.SignUpRequest(
                        nickname="Alice", password="another horse battery staple"
                    )
                ),
                grpc.StatusCode.ALREADY_EXISTS,
                "IDENTITY_CONFLICT",
                {"kind": "nickname"},
            ),
            (
                nickname.SignIn(
                    nickname_pb2.SignInRequest(nickname="alice", password="y")
                ),
                grpc.StatusCode.UNAUTHENTICATED,
                "METHOD_REFUSED",
                {},
            ),
            (
                nickname.SignIn(
                    nickname_pb2.SignInRequest(
                        nickname="bob", password="correct horse battery staple"
                    )
                ),
                grpc.StatusCode.UNAUTHENTICATED,
                "METHOD_REFUSED",
                {},
            ),
            (
                nickname.SignIn(
                    nickname_pb2.SignInRequest(
                        nickname="alice",
                        password="correct horse battery staple",
                        attr_values=[no_value],
                    )
                ),
                grpc.StatusCode.INVALID_ARGUMENT,
                "ITEM_INVALID",
                {"registry": "sessions.attrs", "key": "1"},
            ),
        ):
            with self.assertRaises(GrpcError) as error:
                await call
            self.assertEqual(
                (
                    error.exception.code,
                    error.exception.reason,
                    error.exception.metadata,
                ),
                (code, reason, metadata),
            )

    async def get_code(self) -> str:
        """The code of the last mail, once the mail is out."""
        auth = t.cast(TstEmailCodeAuthUnit, self.project.auth)
        await auth.dispatcher.join()
        mailer = t.cast(MemoryMailer, self.project.mail.mailer)
        text = mailer.get_sent()[-1].text
        match = re.match(r"Your code is (\d+)\.", text)
        assert match is not None
        return match[1]

    async def test_an_email_signs_up_and_in_by_its_code(self) -> None:
        client = await self.connect(TstEmailCodeProject)
        email_code = client.auth_methods_email_code
        challenge = (
            await email_code.StartSignUp(
                email_code_pb2.StartSignUpRequest(email="al@b.c")
            )
        ).result.challenge
        self.assertEqual(challenge.code, challenges_pb2.CodeChallenge(length=6))
        answer = sign_up_pb2.AnswerSignUpRequest(
            attempt_uid=challenge.attempt_uid, code=await self.get_code()
        )
        signed_up = (await client.auth_sign_up.AnswerSignUp(answer)).result.signed_up
        challenge = (
            await email_code.StartSignIn(
                email_code_pb2.StartSignInRequest(email="AL@b.c")
            )
        ).result.challenge
        answer_in = sign_in_pb2.AnswerSignInRequest(
            attempt_uid=challenge.attempt_uid, code=await self.get_code()
        )
        signed_in = (await client.auth_sign_in.AnswerSignIn(answer_in)).result.signed_in
        caller = await self.project.auth.sessions.authenticate(signed_in.token)
        self.assertEqual(
            (caller.uid, caller.session_uid), (signed_up.uid, signed_in.session_uid)
        )

    async def test_the_answers_tell_their_errors(self) -> None:
        client = await self.connect(TstEmailCodeProject)
        start = email_code_pb2.StartSignUpRequest(email="al@b.c")
        challenge = (
            await client.auth_methods_email_code.StartSignUp(start)
        ).result.challenge
        code = await self.get_code()
        wrong = f"{(int(code) + 1) % 10**6:06d}"
        # a call starts once made: made in turn, so that the answer of another
        # flow, taking the attempt, comes last
        for call, code_of_status, reason in (
            (
                lambda: client.auth_sign_up.AnswerSignUp(
                    sign_up_pb2.AnswerSignUpRequest(
                        attempt_uid=challenge.attempt_uid, code=wrong
                    )
                ),
                grpc.StatusCode.UNAUTHENTICATED,
                "METHOD_REFUSED",
            ),
            (
                lambda: client.auth_sign_up.AnswerSignUp(
                    sign_up_pb2.AnswerSignUpRequest(attempt_uid="gone", code=code)
                ),
                grpc.StatusCode.NOT_FOUND,
                "ATTEMPT_NOT_FOUND",
            ),
            (
                # an attempt of another flow
                lambda: client.auth_sign_in.AnswerSignIn(
                    sign_in_pb2.AnswerSignInRequest(
                        attempt_uid=challenge.attempt_uid, code=code
                    )
                ),
                grpc.StatusCode.NOT_FOUND,
                "ATTEMPT_NOT_FOUND",
            ),
        ):
            with self.assertRaises(GrpcError) as error:
                await call()
            self.assertEqual(
                (error.exception.code, error.exception.reason),
                (code_of_status, reason),
            )

    async def test_a_flow_its_toggle_closes_is_refused(self) -> None:
        nickname = (
            await self.connect(TstNicknameProject, AUTH_SIGN_UP_NICKNAME_ENABLED="off")
        ).auth_methods_nickname
        with self.assertRaises(GrpcError) as error:
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(
                    nickname="a", password="correct horse battery staple"
                )
            )
        self.assertEqual(error.exception.code, grpc.StatusCode.PERMISSION_DENIED)

    async def test_the_sign_up_its_toggle_closes_is_refused_the_sign_in_not(
        self,
    ) -> None:
        nickname = (
            await self.connect(TstNicknameProject, AUTH_SIGN_UP_ENABLED="off")
        ).auth_methods_nickname
        for call, code_of_status in (
            (
                nickname.SignUp(
                    nickname_pb2.SignUpRequest(
                        nickname="a", password="correct horse battery staple"
                    )
                ),
                grpc.StatusCode.PERMISSION_DENIED,
            ),
            (
                nickname.SignIn(
                    nickname_pb2.SignInRequest(
                        nickname="a", password="correct horse battery staple"
                    )
                ),
                grpc.StatusCode.UNAUTHENTICATED,
            ),
        ):
            with self.assertRaises(GrpcError) as error:
                await call
            self.assertEqual(error.exception.code, code_of_status)

    async def test_a_user_signs_up_and_in_then_calls_by_its_token(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        sign_in = nickname_pb2.SignInRequest(
            nickname="alice", password="correct horse battery staple"
        )
        signed_up = (
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(
                    nickname="alice", password="correct horse battery staple"
                )
            )
        ).result.signed_up
        await self.project.auth.storage.access.members.add(
            AuthMembership(group="app.grp_admins", profile_uid=signed_up.uid)
        )
        token = (await nickname.SignIn(sign_in)).result.signed_in.token
        bearer = [("authorization", f"Bearer {token}")]
        members = client.auth_access_members
        request = members_pb2.ListMembersRequest(group="app.grp_admins")
        reply = await members.ListMembers(request, metadata=bearer)
        self.assertEqual(list(reply.profile_uids), [signed_up.uid])
        # open to anyone, signed in or not
        await client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest(), metadata=bearer
        )
        await nickname.SignIn(sign_in, metadata=bearer)
        for metadata, code, reason in (
            ([], grpc.StatusCode.PERMISSION_DENIED, "PERMISSION_DENIED"),
            (
                [("authorization", "Bearer unknown")],
                grpc.StatusCode.UNAUTHENTICATED,
                "SESSION_NOT_FOUND",
            ),
        ):
            with self.subTest(metadata=metadata):
                with self.assertRaises(GrpcError) as error:
                    await members.ListMembers(request, metadata=metadata)
                self.assertEqual(
                    (error.exception.code, error.exception.reason), (code, reason)
                )
