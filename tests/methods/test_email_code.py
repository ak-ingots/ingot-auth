"""The method of an email and a code sent to it, in the background."""

import asyncio
import re
import typing as t
import unittest
from unittest import mock

from ingot_mail.contrib.memory import MemoryMailer
from ingot_mail.mail import Mail
from ingots.defaults.operations import OperationPermissionsError
from ingots.puer import Slot

from ingot_auth.__main__ import AuthMemoryProject, AuthMemoryUnit
from ingot_auth.access.strategies import AuthGroupsGrants
from ingot_auth.methods import (
    AuthCodeChallenge,
    AuthMethodInvalidError,
    AuthMethodRefusedError,
    AuthMethodsUnit,
    AuthVerified,
)
from ingot_auth.methods.email_code import (
    AuthEmailCodeConfigs,
    AuthEmailCodeMethod,
    AuthEmailCodeStart,
    AuthEmailCodeState,
    AuthEmailSignUpPolicies,
)
from ingot_auth.policies import AuthLengthConfig, AuthLengthPolicy
from ingot_auth.settings import AuthConfigs, AuthSettingsUnit
from ingot_auth.sign_in import (
    AuthAnswerSignInParameters,
    AuthSignedIn,
    AuthSignInChallenge,
    AuthStartSignInParameters,
)
from ingot_auth.sign_up import (
    AuthAnswerSignUpParameters,
    AuthSignedUp,
    AuthSignUpChallenge,
    AuthStartSignUpParameters,
)
from ingot_auth.storages import AuthIdentity, AuthIdentityConflictError

from tests import OWN, OperationsMixin


class EmailLength(AuthLengthPolicy):
    CONFIG = AuthLengthConfig(max=20)


class TstEmailCodeMethod(AuthEmailCodeMethod):
    policies_sign_up_email = AuthEmailSignUpPolicies(EmailLength)


class TstMethodsUnit(AuthMethodsUnit):
    email_code = Slot(TstEmailCodeMethod)


class TstAuthUnit(AuthMemoryUnit):
    methods = Slot(TstMethodsUnit)


class TstConfigs(AuthEmailCodeConfigs, AuthConfigs):
    pass


class TstSettingsUnit(AuthSettingsUnit):
    configs = Slot(TstConfigs)


class TstProject(AuthMemoryProject):
    settings = Slot(TstSettingsUnit)
    auth = Slot(TstAuthUnit)


class EmailCodeTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    project: TstProject

    @t.override
    def setUp(self) -> None:
        self.project = TstProject()

    async def get_mails(self) -> list[tuple[str, str]]:
        """The mails sent once those in the background are: to whom, the code or not."""
        async with asyncio.timeout(10):
            await self.project.auth.dispatcher.join()
        mails = []
        for mail in self.project.mail.mailer.get_sent():
            code = re.search(r"\b\d{6}\b", mail.text)
            mails.append((mail.to[0], code[0] if code else mail.subject))
        return mails

    async def start_sign_up(self, email: str) -> str:
        """Starts a sign-up, giving its attempt."""
        result = await self.run_operation(
            self.project.auth.sign_up.op_start,
            AuthStartSignUpParameters(
                method="email_code", parameters=AuthEmailCodeStart(email=email)
            ),
            self.project.auth.get_caller(),
        )
        assert isinstance(result, AuthSignUpChallenge)
        self.assertEqual(result.challenge, AuthCodeChallenge(length=6))
        return result.attempt_uid

    async def answer_sign_up(self, attempt_uid: str, code: str) -> str:
        """Ends a sign-up, giving the uid of the profile."""
        result = await self.run_operation(
            self.project.auth.sign_up.op_answer,
            AuthAnswerSignUpParameters(attempt_uid=attempt_uid, answer=code),
            self.project.auth.get_caller(),
        )
        assert isinstance(result, AuthSignedUp)
        return result.uid

    async def sign_up(self, email: str) -> str:
        attempt_uid = await self.start_sign_up(email)
        return await self.answer_sign_up(attempt_uid, (await self.get_mails())[-1][1])

    async def start_sign_in(self, email: str) -> str:
        """Starts a sign-in, giving its attempt."""
        result = await self.run_operation(
            self.project.auth.sign_in.op_start,
            AuthStartSignInParameters(
                method="email_code", parameters=AuthEmailCodeStart(email=email)
            ),
            self.project.auth.get_caller(),
        )
        assert isinstance(result, AuthSignInChallenge)
        self.assertEqual(result.challenge, AuthCodeChallenge(length=6))
        return result.attempt_uid

    async def answer_sign_in(self, attempt_uid: str, code: str) -> AuthSignedIn:
        result = await self.run_operation(
            self.project.auth.sign_in.op_answer,
            AuthAnswerSignInParameters(attempt_uid=attempt_uid, answer=code),
            self.project.auth.get_caller(),
        )
        assert isinstance(result, AuthSignedIn)
        return result

    async def test_an_email_too_long_is_refused_in_every_flow(self) -> None:
        for flow in (self.start_sign_up, self.start_sign_in):
            with self.subTest(flow=flow.__name__):
                with self.assertRaises(AuthMethodInvalidError) as error:
                    await flow("\ufdfa" * 255)
                self.assertEqual(error.exception.policies, ("length",))
        await self.start_sign_in("x" * 254)

    async def test_a_sign_up_sends_a_code_and_takes_it_back(self) -> None:
        attempt_uid = await self.start_sign_up("  Alice@Example.COM ")
        [(email, code)] = await self.get_mails()
        self.assertEqual(email, "alice@example.com")
        wrong = f"{(int(code) + 1) % 10**6:06d}"
        with self.assertRaises(AuthMethodRefusedError):
            await self.answer_sign_up(attempt_uid, wrong)
        uid = await self.answer_sign_up(attempt_uid, code)
        identities = self.project.auth.storage.profiles.identities
        self.assertEqual(await identities.find_uid("email", "alice@example.com"), uid)

    async def test_a_bound_email_signs_in_by_its_code(self) -> None:
        uid = await self.sign_up("al@b.c")
        attempt_uid = await self.start_sign_in("AL@b.c")
        code = (await self.get_mails())[-1][1]
        signed_in = await self.answer_sign_in(attempt_uid, code)
        caller = await self.project.auth.sessions.authenticate(signed_in.token)
        self.assertEqual(caller.uid, uid)

    async def test_a_code_is_good_for_its_attempt_alone(self) -> None:
        with mock.patch.object(
            TstEmailCodeMethod, "_create_code", side_effect=["111111", "222222"]
        ):
            alice = await self.start_sign_up("al@b.c")
            mallory = await self.start_sign_up("mal@b.c")
        with self.assertRaises(AuthMethodRefusedError):
            await self.answer_sign_up(alice, "222222")
        await self.answer_sign_up(mallory, "222222")
        await self.answer_sign_up(alice, "111111")

    async def test_an_email_taken_is_told_only_after_its_code(self) -> None:
        await self.sign_up("al@b.c")
        attempt_uid = await self.start_sign_up("al@b.c")
        with self.assertRaises(AuthIdentityConflictError):
            await self.answer_sign_up(attempt_uid, (await self.get_mails())[-1][1])

    async def test_a_sign_up_keeps_the_policies_of_the_email(self) -> None:
        with self.assertRaises(AuthMethodInvalidError) as error:
            await self.start_sign_up("alice.liddell@example.com")
        self.assertEqual(
            (error.exception.field, error.exception.policies), ("email", ("length",))
        )
        self.assertEqual(await self.get_mails(), [])

    async def test_an_email_that_may_not_sign_in_is_asked_alike(self) -> None:
        await self.sign_up("al@b.c")
        denied = ("al@b.c", "The sign-in by email is closed to you")
        for email, mails in (("unbound@b.c", []), ("al@b.c", [denied])):
            before = len(await self.get_mails())
            with (
                self.subTest(email=email),
                mock.patch.object(
                    AuthGroupsGrants, "get_permissions", return_value=OWN
                ) as get_permissions,
                mock.patch("secrets.randbelow", return_value=7),
            ):
                attempt_uid = await self.start_sign_in(email)
                get_permissions.assert_called_once()  # as much work in each
                self.assertEqual((await self.get_mails())[before:], mails)
                # no code sent is good, the one made is random, seven here
                with self.assertRaises(AuthMethodRefusedError):
                    await self.answer_sign_in(attempt_uid, "000000")

    async def test_an_attempt_begun_before_the_email_is_bound_signs_no_one_in(
        self,
    ) -> None:
        # the code made for it, sent to no one, is random: seven here
        with mock.patch("secrets.randbelow", return_value=7):
            attempt_uid = await self.start_sign_in("al@b.c")
        await self.sign_up("al@b.c")
        with self.assertRaises(AuthMethodRefusedError):
            await self.answer_sign_in(attempt_uid, "000000")

    async def test_a_start_replies_before_the_mail_is_sent(self) -> None:
        sending = asyncio.Event()
        send = MemoryMailer._send

        async def send_later(self: MemoryMailer, mail: Mail, sender: str) -> None:
            await sending.wait()
            await send(self, mail, sender)

        with mock.patch.object(MemoryMailer, "_send", send_later):
            async with asyncio.timeout(10):
                await self.start_sign_up("al@b.c")
            self.assertEqual(self.project.mail.mailer.get_sent(), ())
            sending.set()
            self.assertEqual(len(await self.get_mails()), 1)

    async def test_a_mail_failing_is_logged_and_the_attempt_stays(self) -> None:
        with (
            mock.patch.object(MemoryMailer, "_send", side_effect=OSError("down")),
            mock.patch.object(
                TstEmailCodeMethod, "_create_code", return_value="123456"
            ),
            self.assertLogs("ingots.defaults.operations", "WARNING") as logs,
        ):
            attempt_uid = await self.start_sign_up("al@b.c")
            await self.get_mails()
        [record] = logs.records
        self.assertIn("AuthSendCodeOperation", record.getMessage())
        self.assertNotIn("123456", logs.output[0])
        # the code had it come is good still, as the attempt lives
        await self.answer_sign_up(attempt_uid, "123456")

    async def test_no_policy_nor_sending_logs_the_email_or_the_code(self) -> None:
        await self.sign_up("al@b.c")
        with self.assertLogs("ingots.defaults.operations", "DEBUG") as logs:
            await self.start_sign_in("al@b.c")
            with mock.patch.object(
                AuthGroupsGrants, "get_permissions", return_value=OWN
            ):
                await self.start_sign_in("al@b.c")
            await self.start_sign_up("al@b.c")
            code = (await self.get_mails())[1][1]
        done = [line for line in logs.output if "done" in line]
        lines = [s for s in done if "AuthSend" in s or "EmailLength" in s]
        # of the policies, one a start and one of the sign-up, two codes and the denial
        self.assertEqual(len(lines), 7)
        for line in lines:
            self.assertNotIn("al@b.c", line)
            self.assertNotIn(code, line)

    async def test_a_flow_closed_by_its_toggle_is_refused(self) -> None:
        for flow, start, other in (
            ("SIGN_UP", self.start_sign_up, self.start_sign_in),
            ("SIGN_IN", self.start_sign_in, self.start_sign_up),
        ):
            with self.subTest(flow=flow):
                self.project = TstProject()
                self.project.settings.configs.apply(
                    {f"AUTH_{flow}_EMAIL_CODE_ENABLED": False}
                )
                with self.assertRaises(OperationPermissionsError):
                    await start("al@b.c")
                await other("al@b.c")
                async with asyncio.timeout(10):  # before the project goes
                    await self.project.events.join()

    async def test_no_code_and_no_email_go_into_the_logs(self) -> None:
        with self.assertLogs(level="DEBUG") as logs:
            attempt_uid = await self.start_sign_up("al@b.c")
            wrong = "x-wrong"
            with self.assertRaises(AuthMethodRefusedError):
                await self.answer_sign_up(attempt_uid, wrong)
            await self.answer_sign_up(attempt_uid, (await self.get_mails())[-1][1])
            attempt_uid = await self.start_sign_in("al@b.c")
            await self.answer_sign_in(attempt_uid, (await self.get_mails())[-1][1])
        shown = "\n".join(logs.output)
        self.assertIn("AuthEmailCodeStart()", shown)
        self.assertIn(f"AuthAnswerSignInParameters(attempt_uid={attempt_uid!r})", shown)
        codes = [code for _, code in await self.get_mails()]
        for secret in (wrong, "al@b.c", *codes):
            self.assertNotIn(secret, shown)

    def test_no_repr_of_what_a_method_verifies_tells_it(self) -> None:
        for value in (
            AuthVerified(subject="al@b.c", secret="s3cret"),
            AuthIdentity(kind="email", value="al@b.c", profile_uid="a1"),
            self.project.auth.methods.email_code._ask("al@b.c", "123456"),
        ):
            with self.subTest(type(value).__name__):
                self.assertNotRegex(repr(value), "al@b.c|s3cret|123456")

    def test_the_state_kept_holds_no_code(self) -> None:
        method_unit = self.project.auth.methods.email_code
        step = t.cast(t.Any, method_unit._ask("al@b.c", "123456"))
        state: AuthEmailCodeState = step.state
        data = method_unit.dump_state(state)
        self.assertEqual(data, {"email": "al@b.c", "digest": state.digest})
        self.assertNotIn("123456", str(data))
        self.assertNotIn(state.digest, repr(state))
        self.assertEqual(method_unit.load_state(data), state)

    def test_the_code_is_in_the_text_of_the_mail_alone(self) -> None:
        method_unit = self.project.auth.methods.email_code
        mail = method_unit._build_code_mail("al@b.c", "123456")
        self.assertIn("Your code is 123456.", mail.text)
        for shown in (mail.subject, repr(mail)):
            self.assertNotIn("123456", shown)

    def test_a_code_is_of_its_length(self) -> None:
        method_unit = self.project.auth.methods.email_code
        with mock.patch("secrets.randbelow", return_value=7) as draw:
            self.assertEqual(method_unit._create_code(), "000007")
        draw.assert_called_once_with(1_000_000)
