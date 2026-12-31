"""The operations of the sign-in, the sign-up and the email code, told by method."""

import asyncio
import re
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import Caller, OperationPermissionsError
from ingots.testing import ProjectFixture, ProjectTestCase
from opentelemetry.sdk.trace import ReadableSpan

from ingot_auth.access.strategies import AuthGroupsGrants
from ingot_auth.contrib.otel import (
    AuthMethodOTelAttrs,
    AuthOTelMethod,
    AuthOTelSendCodeOperation,
    AuthOTelSendDenialOperation,
    AuthOTelStartSignInOperation,
    AuthOTelStartSignUpOperation,
)
from ingot_auth.methods import AuthMethodNotFoundError, AuthMethodRefusedError
from ingot_auth.methods.email_code import (
    AuthEmailCodeStart,
    AuthSendCodeOperation,
    AuthSendDenialOperation,
)
from ingot_auth.methods.nickname import AuthNicknameStart
from ingot_auth.sign_in import (
    AuthSignInChallenge,
    AuthStartSignInOperation,
    AuthStartSignInParameters,
)
from ingot_auth.sign_up import (
    AuthAnswerSignUpParameters,
    AuthSignedUp,
    AuthSignUpChallenge,
    AuthStartSignUpOperation,
    AuthStartSignUpParameters,
)
from ingot_auth.testing.methods import AuthTestingStart

from .otel_fixtures import (
    CLASS,
    EMAIL,
    METHOD,
    NAME,
    NICKNAME,
    OUTCOME,
    PASSWORD,
    TstProject,
    get_all_values,
    get_points,
    get_spans,
)
from tests import OWN, OperationsMixin

START_UP = "AuthStartSignUpOperation"
START_IN = "AuthStartSignInOperation"
SEND_CODE = "AuthSendCodeOperation"
SEND_DENIAL = "AuthSendDenialOperation"


class OperationAttrsTestCase(OperationsMixin, ProjectTestCase):
    project = ProjectFixture(TstProject)

    async def start_up(self, method: str, parameters: object) -> t.Any:
        return await self.run_operation(
            self.project.auth.sign_up.op_start,
            AuthStartSignUpParameters(method=method, parameters=parameters),
            self.project.auth.get_caller(),
        )

    async def start_in(self, method: str, parameters: object) -> t.Any:
        return await self.run_operation(
            self.project.auth.sign_in.op_start,
            AuthStartSignInParameters(method=method, parameters=parameters),
            self.project.auth.get_caller(),
        )

    async def get_mails(self) -> list[tuple[str, str]]:
        """The mails sent once those in the background are: to whom, the code."""
        async with asyncio.timeout(10):
            await self.project.auth.dispatcher.join()
        mails = []
        for mail in self.project.mail.mailer.get_sent():
            code = re.search(r"\b\d{6}\b", mail.text)
            mails.append((mail.to[0], code[0] if code else ""))
        return mails

    def get_span(self, cls: str) -> ReadableSpan:
        [span] = get_spans(self.project, cls)
        return span

    def assert_told(
        self, cls: str, name: str, method: str, outcome: str = "ok"
    ) -> None:
        """The one run of ``cls`` in its span and in its point, ``method`` told."""
        attrs = self.get_span(cls).attributes or {}
        self.assertEqual(attrs[NAME], name)
        self.assertEqual(attrs[CLASS], cls)  # that of the core
        self.assertEqual(attrs[METHOD], method)
        self.assertEqual(attrs[OUTCOME], outcome)
        [point] = get_points(self.project, cls)
        self.assertEqual(point.count, 1)
        point_attrs = dict(point.attributes or {})
        self.assertEqual(point_attrs[METHOD], method)
        self.assertEqual(point_attrs[NAME], name)
        self.assertEqual(point_attrs[OUTCOME], outcome)
        self.assertNotIn(EMAIL, point_attrs.values())

    async def test_a_sign_up_start_tells_its_method(self) -> None:
        result = await self.start_up("email_code", AuthEmailCodeStart(email=EMAIL))

        self.assertIsInstance(result, AuthSignUpChallenge)
        self.assert_told(START_UP, "auth.sign_up.op_start", "email_code")

    async def test_a_sign_in_start_tells_its_method(self) -> None:
        result = await self.start_in("email_code", AuthEmailCodeStart(email=EMAIL))

        self.assertIsInstance(result, AuthSignInChallenge)
        self.assert_told(START_IN, "auth.sign_in.op_start", "email_code")

    async def test_a_sign_in_refused_tells_its_method_all_the_same(self) -> None:
        with self.assertRaises(AuthMethodRefusedError):
            await self.start_in(
                "nickname", AuthNicknameStart(nickname=NICKNAME, password=PASSWORD)
            )

        self.assert_told(START_IN, "auth.sign_in.op_start", "nickname", "failed")

    async def test_the_code_sent_by_a_start_tells_its_method(self) -> None:
        await self.start_up("email_code", AuthEmailCodeStart(email=EMAIL))
        await self.get_mails()

        self.assert_told(
            SEND_CODE, "auth.methods.email_code.op_send_code", "email_code"
        )

    async def test_the_denial_of_a_sign_in_tells_its_method(self) -> None:
        challenge = await self.start_up("email_code", AuthEmailCodeStart(email=EMAIL))
        [(_, code)] = await self.get_mails()
        await self.run_operation(
            self.project.auth.sign_up.op_answer,
            AuthAnswerSignUpParameters(attempt_uid=challenge.attempt_uid, answer=code),
            self.project.auth.get_caller(),
        )
        # the profile may not sign in by the method: the mail of the denial
        with mock.patch.object(AuthGroupsGrants, "get_permissions", return_value=OWN):
            await self.start_in("email_code", AuthEmailCodeStart(email=EMAIL))
        await self.get_mails()

        self.assert_told(
            SEND_DENIAL, "auth.methods.email_code.op_send_denial", "email_code"
        )

    async def test_a_method_out_of_the_catalogue_is_other(self) -> None:
        cases = (
            ("testing", "a method of the application"),
            ("nope", "a name no slot has"),
            ("Email_Code", "a name of the catalogue, not as it is"),
            (EMAIL, "what a client sends as it pleases"),
        )
        for name, why in cases:
            with self.subTest(why):
                before = len(get_spans(self.project, START_UP))
                if name == "testing":
                    await self.start_up(name, AuthTestingStart(subject="al"))
                else:
                    with self.assertRaises(AuthMethodNotFoundError):
                        await self.start_up(name, AuthTestingStart(subject="al"))
                spans = get_spans(self.project, START_UP)
                self.assertEqual(len(spans), before + 1)
                self.assertEqual((spans[-1].attributes or {})[METHOD], "other")
        values = {
            point.attributes[METHOD]  # type: ignore[index]
            for point in get_points(self.project, START_UP)
        }
        self.assertEqual(values, {"other"})
        self.assertNotIn(EMAIL, get_all_values(self.project))

    async def test_a_run_refused_tells_no_method(self) -> None:
        nobody = Caller(uid="nobody")
        for start, cls in ((self.start_up, START_UP), (self.start_in, START_IN)):
            with self.subTest(cls=cls):
                parameters = (
                    AuthStartSignUpParameters
                    if cls == START_UP
                    else AuthStartSignInParameters
                )(method="email_code", parameters=AuthEmailCodeStart(email=EMAIL))
                factory = (
                    self.project.auth.sign_up.op_start
                    if cls == START_UP
                    else self.project.auth.sign_in.op_start
                )
                with self.assertRaises(OperationPermissionsError):
                    await self.run_operation(factory, parameters, nobody)
                attrs = self.get_span(cls).attributes or {}
                self.assertEqual(attrs[OUTCOME], "refused")
                self.assertNotIn(METHOD, attrs)
                [point] = get_points(self.project, cls)
                self.assertNotIn(METHOD, point.attributes or {})

    async def test_no_email_code_or_uid_is_told(self) -> None:
        challenge = await self.start_up("email_code", AuthEmailCodeStart(email=EMAIL))
        [(_, code)] = await self.get_mails()
        signed_up = await self.run_operation(
            self.project.auth.sign_up.op_answer,
            AuthAnswerSignUpParameters(attempt_uid=challenge.attempt_uid, answer=code),
            self.project.auth.get_caller(),
        )
        assert isinstance(signed_up, AuthSignedUp)
        sign_in = await self.start_in("email_code", AuthEmailCodeStart(email=EMAIL))
        with mock.patch.object(AuthGroupsGrants, "get_permissions", return_value=OWN):
            await self.start_in("email_code", AuthEmailCodeStart(email=EMAIL))
        with self.assertRaises(AuthMethodRefusedError):
            await self.start_in(
                "nickname", AuthNicknameStart(nickname=NICKNAME, password=PASSWORD)
            )
        await self.get_mails()

        classes = {
            (span.attributes or {})[CLASS]
            for span in self.project.otel.exporter.get_finished_spans()
        }
        self.assertGreaterEqual(classes, {START_UP, START_IN, SEND_CODE, SEND_DENIAL})
        told = [str(value) for value in get_all_values(self.project)]
        secrets: tuple[str, ...] = (
            EMAIL,
            "secret",
            code,
            signed_up.uid,
            sign_in.attempt_uid,
        )
        secrets += (NICKNAME, PASSWORD, "correct horse")
        for secret in secrets:
            for value in told:
                self.assertNotIn(secret, value)


class ContribTestCase(unittest.TestCase):
    def test_the_class_told_is_that_of_the_core(self) -> None:
        for contrib, core in (
            (AuthOTelStartSignInOperation, AuthStartSignInOperation),
            (AuthOTelStartSignUpOperation, AuthStartSignUpOperation),
            (AuthOTelSendCodeOperation, AuthSendCodeOperation),
            (AuthOTelSendDenialOperation, AuthSendDenialOperation),
        ):
            with self.subTest(core.__name__):
                self.assertEqual(contrib.OTEL_CLASS, core.__name__)
                self.assertTrue(issubclass(contrib, core))
        self.assertEqual(
            {member.value for member in AuthOTelMethod},
            {"nickname", "email_code", "other"},
        )
        self.assertEqual(AuthMethodOTelAttrs.__required_keys__, {"method"})
