"""The flows of the methods over gRPC: the sign-up, the sign-in, their answers."""

import re

import grpc
from ingot_grpcio.grpc.errors import GrpcError

from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.api.methods.email_code.v1 import email_code_pb2
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.api.methods.v1 import challenges_pb2
from ingot_auth.api.sessions.v1 import sessions_pb2
from ingot_auth.api.sign_in.v1 import sign_in_pb2
from ingot_auth.api.sign_up.v1 import sign_up_pb2

from .fixtures import PASSWORD, Bearer, GrpcTestCase, TstProject

EMAIL = "al@b.c"
# what a client gives: a purpose a server does not know is passed by; the IP
# is not for it to tell
CONTEXT = [
    attrs_pb2.AttrValue(name="device", str_value="iPhone"),
    attrs_pb2.AttrValue(name="locale", str_value="ru"),
    attrs_pb2.AttrValue(name="ip", str_value="6.6.6.6"),
]
CONSENT = [attrs_pb2.ATTR_PURPOSE_FUNCTIONAL, attrs_pb2.ATTR_PURPOSE_UNSPECIFIED]
KEPT = {"device": "iPhone", "locale": "ru", "ip": "127.0.0.1"}


class FlowsTestCase(GrpcTestCase):
    async def read_code(self) -> str:
        """The code of the last mail, once the mail is out."""
        await self.project.auth.dispatcher.join()
        mailer = self.project.mail.mailer
        match = re.match(r"Your code is (\d+)\.", mailer.get_sent()[-1].text)
        assert match is not None
        return match[1]

    async def get_signed_up_context(self, uid: str) -> dict[str, object]:
        record = await self.project.auth.storage.sign_up.records.get(uid)
        return dict(record.context)

    async def get_signed_in_context(self, token: str) -> dict[str, object]:
        bearer: Bearer = [("authorization", f"Bearer {token}")]
        listed = await self.client.auth_sessions.ListOwnSessions(
            sessions_pb2.ListOwnSessionsRequest(), metadata=bearer
        )
        (session,) = listed.sessions
        return {value.name: value.str_value for value in session.context}

    async def test_a_nickname_signs_up_and_in_with_the_context_of_its_calls(
        self,
    ) -> None:
        nickname = (await self.connect()).auth_methods_nickname
        signed_up = await nickname.SignUp(
            nickname_pb2.SignUpRequest(
                nickname="Alice", password=PASSWORD, context=CONTEXT, consent=CONSENT
            )
        )
        uid = signed_up.result.signed_up.uid
        self.assertEqual(await self.get_signed_up_context(uid), KEPT)
        signed_in = await nickname.SignIn(
            nickname_pb2.SignInRequest(
                nickname="alice", password=PASSWORD, context=CONTEXT, consent=CONSENT
            )
        )
        result = signed_in.result.signed_in
        self.assertEqual(await self.get_signed_in_context(result.token), KEPT)
        caller = await self.project.auth.sessions.authenticate(result.token)
        self.assertEqual((caller.uid, caller.session_uid), (uid, result.session_uid))

    async def test_an_email_signs_up_and_in_by_the_code_sent_to_it(self) -> None:
        client = await self.connect()
        started = await client.auth_methods_email_code.StartSignUp(
            email_code_pb2.StartSignUpRequest(
                email=EMAIL, context=CONTEXT, consent=CONSENT
            )
        )
        challenge = started.result.challenge
        self.assertEqual(challenge.code, challenges_pb2.CodeChallenge(length=8))
        signed_up = await client.auth_sign_up.AnswerSignUp(
            sign_up_pb2.AnswerSignUpRequest(
                attempt_uid=challenge.attempt_uid, code=await self.read_code()
            )
        )
        uid = signed_up.result.signed_up.uid
        self.assertEqual(await self.get_signed_up_context(uid), KEPT)
        started_in = await client.auth_methods_email_code.StartSignIn(
            email_code_pb2.StartSignInRequest(
                email=EMAIL, context=CONTEXT, consent=CONSENT
            )
        )
        signed_in = await client.auth_sign_in.AnswerSignIn(
            sign_in_pb2.AnswerSignInRequest(
                attempt_uid=started_in.result.challenge.attempt_uid,
                code=await self.read_code(),
            )
        )
        result = signed_in.result.signed_in
        self.assertEqual(await self.get_signed_in_context(result.token), KEPT)
        caller = await self.project.auth.sessions.authenticate(result.token)
        self.assertEqual(caller.uid, uid)

    async def test_a_flow_runs_for_the_auth_whatever_token_a_call_bears(self) -> None:
        nickname = (await self.connect()).auth_methods_nickname
        alice = await self.add_user("alice")
        request = nickname_pb2.SignInRequest(nickname="alice", password=PASSWORD)
        unknown = [("authorization", "Bearer unknown")]
        for metadata in (alice.bearer, unknown):
            with self.subTest(metadata=metadata):
                reply = await nickname.SignIn(request, metadata=metadata)
                self.assertTrue(reply.result.signed_in.token)

    async def test_a_nickname_of_nobody_is_refused_as_a_wrong_password(self) -> None:
        nickname = (await self.connect()).auth_methods_nickname
        await self.sign_up("alice")
        statuses = []
        for name, password in (("alice", "wrong"), ("nobody", PASSWORD)):
            request = nickname_pb2.SignInRequest(nickname=name, password=password)
            error = await self.assert_refused(
                nickname.SignIn(request),
                grpc.StatusCode.UNAUTHENTICATED,
                "METHOD_REFUSED",
            )
            statuses.append(error.status)
        self.assertEqual(statuses[0], statuses[1])

    async def test_an_email_is_told_to_be_taken_only_by_its_code(self) -> None:
        client = await self.connect()
        start = client.auth_methods_email_code.StartSignUp
        answer = client.auth_sign_up.AnswerSignUp
        for is_taken in (False, True):
            with self.subTest(is_taken=is_taken):
                started = await start(email_code_pb2.StartSignUpRequest(email=EMAIL))
                challenge = started.result.challenge
                self.assertEqual(challenge.code.length, 8)
                call = answer(
                    sign_up_pb2.AnswerSignUpRequest(
                        attempt_uid=challenge.attempt_uid, code=await self.read_code()
                    )
                )
                if is_taken:
                    await self.assert_refused(
                        call,
                        grpc.StatusCode.ALREADY_EXISTS,
                        "IDENTITY_CONFLICT",
                        {"kind": "email"},
                    )
                else:
                    await call

    async def test_an_answer_is_refused_by_what_is_wrong(self) -> None:
        client = await self.connect()
        started = await client.auth_methods_email_code.StartSignUp(
            email_code_pb2.StartSignUpRequest(email=EMAIL)
        )
        attempt_uid = started.result.challenge.attempt_uid
        code = await self.read_code()
        wrong = f"{(int(code) + 1) % 10**8:08d}"
        await self.assert_refused(
            client.auth_sign_up.AnswerSignUp(
                sign_up_pb2.AnswerSignUpRequest(attempt_uid=attempt_uid, code=wrong)
            ),
            grpc.StatusCode.UNAUTHENTICATED,
            "METHOD_REFUSED",
        )
        await self.assert_refused(
            client.auth_sign_up.AnswerSignUp(
                sign_up_pb2.AnswerSignUpRequest(attempt_uid="gone", code=code)
            ),
            grpc.StatusCode.NOT_FOUND,
            "ATTEMPT_NOT_FOUND",
        )
        # of another flow
        await self.assert_refused(
            client.auth_sign_in.AnswerSignIn(
                sign_in_pb2.AnswerSignInRequest(attempt_uid=attempt_uid, code=code)
            ),
            grpc.StatusCode.NOT_FOUND,
            "ATTEMPT_NOT_FOUND",
        )

    async def test_a_context_not_of_its_kinds_is_refused(self) -> None:
        nickname = (await self.connect()).auth_methods_nickname
        device = attrs_pb2.AttrValue(name="device", int_value=7)
        for context, reason, metadata in (
            (
                [device],
                "CONTEXT_INVALID",
                {"context": "auth.sign_in.context", "refused": "device: kind"},
            ),
            ([device, device], "ATTR_VALUE_INVALID", {"name": "device"}),
        ):
            with self.subTest(reason):
                request = nickname_pb2.SignInRequest(
                    nickname="alice", password=PASSWORD, context=context
                )
                await self.assert_refused(
                    nickname.SignIn(request),
                    grpc.StatusCode.INVALID_ARGUMENT,
                    reason,
                    metadata,
                )

    async def test_a_sign_up_its_toggle_closes_is_refused_the_sign_in_not(self) -> None:
        for toggle in ("AUTH_SIGN_UP_NICKNAME_ENABLED", "AUTH_SIGN_UP_ENABLED"):
            with self.subTest(toggle):
                client = await self.connect(TstProject, **{toggle: "off"})
                nickname = client.auth_methods_nickname
                sign_up = nickname_pb2.SignUpRequest(nickname="a", password=PASSWORD)
                with self.assertRaises(GrpcError) as error:
                    await nickname.SignUp(sign_up)
                self.assertEqual(
                    error.exception.code, grpc.StatusCode.PERMISSION_DENIED
                )
                await self.assert_refused(
                    nickname.SignIn(
                        nickname_pb2.SignInRequest(nickname="a", password=PASSWORD)
                    ),
                    grpc.StatusCode.UNAUTHENTICATED,
                    "METHOD_REFUSED",
                )
