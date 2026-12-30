"""The sign-up, its steps and its attempts, those of every flow of a method."""

import asyncio
import dataclasses
import datetime
import pickle
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import (
    ANONYMOUS,
    OperationMetadata,
    OperationPermissionsError,
    PermissionFlags,
    Permissions,
    PermissionsSlot,
)
from ingots.puer import Slot

from ingot_auth.__main__ import AuthMemoryProject, AuthMemoryUnit
from ingot_auth.caches import AuthAttemptNotFoundError
from ingot_auth.contrib.caches.memory import AuthMemoryAttemptsCache
from ingot_auth.methods import (
    AuthChallenge,
    AuthMethodDeniedError,
    AuthMethodInvalidError,
    AuthMethodNotFoundError,
    AuthMethodRefusedError,
    AuthMethodsUnit,
    AuthMethodUnsupportedError,
    AuthStep,
    AuthVerified,
    BaseAuthMethod,
)
from ingot_auth.sign_up import (
    AuthAnswerSignUpParameters,
    AuthSignedUp,
    AuthSignUpChallenge,
    AuthSignUpResult,
    AuthSignUpUnit,
    AuthStartSignUpParameters,
)
from ingot_auth.sign_up.operations import BaseAuthSignUpOperation
from ingot_auth.storages import (
    AuthIdentityConflictError,
    AuthIdentityNotFoundError,
    AuthProfileNotFoundError,
    AuthSecretNotFoundError,
    AuthSignUpRecord,
    AuthSignUpRecordNotFoundError,
    AuthTransactionError,
)
from ingot_auth.testing.methods import (
    AuthTestingMethod,
    AuthTestingStart,
    AuthTestingState,
)

from tests import DOMAINS, OperationsMixin, masks

NOW: t.Final = datetime.datetime(2026, 11, 12, tzinfo=datetime.UTC)
SECOND: t.Final = datetime.timedelta(seconds=1)


class OneStepMethod(BaseAuthMethod[str, str, None]):
    class Flags(PermissionFlags):
        CAN_SIGN_UP = 1 << 0

    # of the kind of the testing method: they share its identifiers
    IDENTIFIER_KIND = "testing"

    permissions = PermissionsSlot(Flags)

    @t.override
    def _get_sign_up_enabled(self) -> bool:
        return True

    @t.override
    def _get_sign_up_permissions(self) -> Permissions:
        return self.permissions(self.permissions.flags.CAN_SIGN_UP)

    @t.override
    async def _start_sign_up(
        self, parameters: str, metadata: OperationMetadata
    ) -> AuthStep:
        return AuthVerified(subject=parameters)


# of the slot one_step of the methods
DOMAINS[OneStepMethod.Flags] = "auth.methods.one_step"


class NoFlowMethod(BaseAuthMethod[str, str, None]):
    pass


class NoFlagMethod(NoFlowMethod):
    """Starts a sign-up, but gives no flag of it."""

    @t.override
    async def _start_sign_up(
        self, parameters: str, metadata: OperationMetadata
    ) -> AuthStep:
        return AuthVerified(subject=parameters)


class TstMethodsUnit(AuthMethodsUnit):
    testing = Slot(AuthTestingMethod)
    one_step = Slot(OneStepMethod)
    no_flow = Slot(NoFlowMethod)
    no_flag = Slot(NoFlagMethod)


class TstAuthUnit(AuthMemoryUnit):
    methods = Slot(TstMethodsUnit)


class TstProject(AuthMemoryProject):
    auth = Slot(TstAuthUnit)


class BaseSignUpTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    """The sign-up run for the caller of a server whose sign-up is open."""

    @t.override
    def setUp(self) -> None:
        self.project = TstProject()
        self.caller = self.project.auth.get_caller()

    async def start(
        self, parameters: object, method: str = "testing"
    ) -> AuthSignUpResult:
        start = AuthStartSignUpParameters(method=method, parameters=parameters)
        result: AuthSignUpResult = await self.run_operation(
            self.project.auth.sign_up.op_start, start, self.caller
        )
        return result

    async def answer(self, attempt_uid: str, answer: str) -> AuthSignUpResult:
        parameters = AuthAnswerSignUpParameters(attempt_uid=attempt_uid, answer=answer)
        result: AuthSignUpResult = await self.run_operation(
            self.project.auth.sign_up.op_answer, parameters, self.caller
        )
        return result

    async def sign_up(
        self, start: object, method: str = "testing", answer: str | None = None
    ) -> str:
        """Signs up to the end, giving the uid of the profile."""
        result = await self.start(start, method)
        if isinstance(result, AuthSignUpChallenge) and answer is not None:
            result = await self.answer(result.attempt_uid, answer)
        assert isinstance(result, AuthSignedUp)
        return result.uid

    async def challenge(self) -> str:
        """Starts a sign-up whose answer is ``1234``, giving its attempt."""
        result = await self.start(AuthTestingStart(subject="a", code="1234"))
        assert isinstance(result, AuthSignUpChallenge)
        return result.attempt_uid


class SignUpTestCase(BaseSignUpTestCase):
    async def test_a_method_of_one_step_signs_up_at_once(self) -> None:
        uid = await self.sign_up(AuthTestingStart(subject="a@b.c"))
        storage_unit = self.project.auth.storage
        self.assertEqual(
            await storage_unit.profiles.identities.find_uid("testing", "a@b.c"), uid
        )
        profile = await storage_unit.profiles.get(uid)
        self.assertEqual(
            await storage_unit.sign_up.records.get(uid),
            AuthSignUpRecord(
                uid=uid, method="testing", signed_up_at=profile.created_at
            ),
        )
        self.assertEqual(await storage_unit.sessions.get_open(uid), ())

    async def test_the_uid_of_a_profile_is_random(self) -> None:
        uids = [await self.sign_up(AuthTestingStart(subject=s)) for s in "ab"]
        for uid in uids:
            self.assertRegex(uid, r"\A[0-9a-f]{32}\Z")
        self.assertNotEqual(*uids)

    async def test_the_secret_of_the_method_is_kept_if_it_gives_one(self) -> None:
        first = await self.sign_up(AuthTestingStart(subject="a", secret="hash-a"))
        second = await self.sign_up(
            AuthTestingStart(subject="b", code="1", secret="hash-b"), answer="1"
        )
        none = await self.sign_up(AuthTestingStart(subject="c"))
        secrets = self.project.auth.storage.profiles.secrets
        self.assertEqual(await secrets.get(first), "hash-a")
        self.assertEqual(await secrets.get(second), "hash-b")
        with self.assertRaises(AuthSecretNotFoundError):
            await secrets.get(none)

    async def test_an_identifier_is_bound_once_whatever_method_of_its_kind(
        self,
    ) -> None:
        await self.sign_up(AuthTestingStart(subject="a@b.c"))
        for start, method in (
            (AuthTestingStart(subject="a@b.c"), "testing"),
            ("a@b.c", "one_step"),
        ):
            with self.subTest(method=method):
                with self.assertRaises(AuthIdentityConflictError) as error:
                    await self.start(start, method)
                self.assertEqual(error.exception.kind, "testing")

    async def test_a_sign_up_failing_midway_leaves_nothing(self) -> None:
        profiles = type(self.project.auth.storage.profiles)
        with (
            mock.patch.object(profiles, "_create", side_effect=OSError),
            mock.patch.object(
                BaseAuthSignUpOperation, "_create_uid", return_value="a1"
            ),
        ):
            with self.assertRaises(OSError):
                await self.start(AuthTestingStart(subject="a@b.c", secret="hash"))
        with self.assertRaises(AuthSecretNotFoundError):
            await self.project.auth.storage.profiles.secrets.get("a1")
        await self.sign_up(AuthTestingStart(subject="a@b.c"))

    async def test_an_unknown_method_is_not_found(self) -> None:
        # password is a slot of the methods, no method
        for name in ("password", "unknown"):
            with self.assertRaises(AuthMethodNotFoundError) as error:
                await self.start("a", method=name)
            self.assertEqual(error.exception.name, name)

    async def test_a_method_runs_only_the_flows_it_takes(self) -> None:
        for name in ("no_flow", "no_flag"):
            with self.subTest(method=name):
                with self.assertRaises(AuthMethodUnsupportedError) as error:
                    await self.start("a", method=name)
                self.assertEqual(error.exception.flow, "sign_up")
        method_unit = self.project.auth.methods.get("no_flow")
        self.assertFalse(
            method_unit.get_sign_up_enabled() or method_unit.get_sign_in_enabled()
        )
        for get in (
            method_unit.get_sign_up_permissions,
            method_unit.get_sign_in_permissions,
        ):
            with self.assertRaises(AuthMethodUnsupportedError):
                get()
        metadata = self.project.operations.create_metadata(caller=self.caller)
        for start, flow in (
            (method_unit.start_sign_up, "sign_up"),
            (method_unit.start_sign_in, "sign_in"),
        ):
            with self.assertRaises(AuthMethodUnsupportedError) as error:
                await start("a", metadata)
            self.assertEqual(error.exception.flow, flow)
        with self.assertRaises(AuthMethodRefusedError):
            await method_unit.answer(None, "x")  # of one step, asking for none


class AttemptTestCase(BaseSignUpTestCase):
    async def test_a_challenge_is_answered_once_to_its_attempt(self) -> None:
        result = await self.start(AuthTestingStart(subject="a@b.c", code="1234"))
        assert isinstance(result, AuthSignUpChallenge)
        self.assertEqual(result.challenge, "code")
        self.assertRegex(result.attempt_uid, r"\A1\.0\.[A-Za-z0-9_-]{43}\Z")
        self.assertNotEqual(await self.challenge(), result.attempt_uid)
        await self.answer(result.attempt_uid, "1234")
        with self.assertRaises(AuthAttemptNotFoundError):
            await self.answer(result.attempt_uid, "1234")

    async def test_answers_refused_end_the_attempt_at_the_limit(self) -> None:
        for refused, is_over in ((4, False), (5, True)):
            with self.subTest(refused=refused):
                attempt_uid = await self.challenge()
                for _ in range(refused):
                    with self.assertRaises(AuthMethodRefusedError):
                        await self.answer(attempt_uid, "0000")
                if is_over:
                    with self.assertRaises(AuthAttemptNotFoundError):
                        await self.answer(attempt_uid, "1234")
                else:
                    await self.answer(attempt_uid, "1234")

    async def test_a_second_challenge_goes_on_with_the_failures(self) -> None:
        attempt_uid = await self.challenge()
        for _ in range(4):
            with self.assertRaises(AuthMethodRefusedError):
                await self.answer(attempt_uid, "0000")
        state = AuthTestingState(subject="b", code="5678", secret=None)
        again = AuthChallenge(challenge="another", state=state)
        with mock.patch.object(AuthTestingMethod, "_answer", return_value=again):
            result = await self.answer(attempt_uid, "1234")
        assert isinstance(result, AuthSignUpChallenge)
        with self.assertRaises(AuthMethodRefusedError):
            await self.answer(result.attempt_uid, "0000")
        with self.assertRaises(AuthAttemptNotFoundError):
            await self.answer(result.attempt_uid, "5678")

    async def test_answers_at_once_are_no_more_than_the_limit(self) -> None:
        attempt_uid = await self.challenge()
        method = AuthTestingMethod
        checked = []
        answer = method._answer

        async def answer_slowly(
            self: AuthTestingMethod, state: t.Any, given: str
        ) -> AuthStep:
            checked.append(given)
            await asyncio.sleep(0)  # the others go on meanwhile
            return await answer(self, state, given)

        with mock.patch.object(method, "_answer", answer_slowly):
            async with asyncio.timeout(10):
                outcomes = await asyncio.gather(
                    *(self.answer(attempt_uid, "0000") for _ in range(20)),
                    return_exceptions=True,
                )
        self.assertLessEqual(len(checked), 5)
        self.assertEqual(
            {type(outcome) for outcome in outcomes},
            {AuthMethodRefusedError, AuthAttemptNotFoundError},
        )

    async def test_of_two_right_answers_at_once_one_signs_up(self) -> None:
        attempt_uid = await self.challenge()
        async with asyncio.timeout(10):
            outcomes = await asyncio.gather(
                *(self.answer(attempt_uid, "1234") for _ in range(2)),
                return_exceptions=True,
            )
        self.assertCountEqual(
            [type(outcome) for outcome in outcomes],
            [AuthSignedUp, AuthAttemptNotFoundError],
        )

    async def test_an_attempt_lives_its_ttl_a_refused_answer_giving_no_more(
        self,
    ) -> None:
        self.project.settings.configs.apply({"AUTH_ATTEMPT_TTL": 60})
        self.now = NOW
        for owner in (BaseAuthSignUpOperation, AuthMemoryAttemptsCache):
            self.enterContext(
                mock.patch.object(owner, "_get_now", side_effect=lambda: self.now)
            )
        for seconds, is_found in ((59, True), (60, False)):
            with self.subTest(seconds=seconds):
                self.now = NOW
                attempt_uid = await self.challenge()
                self.now = NOW + 30 * SECOND
                with self.assertRaises(AuthMethodRefusedError):
                    await self.answer(attempt_uid, "0000")
                self.now = NOW + seconds * SECOND
                if is_found:
                    await self.answer(attempt_uid, "1234")
                else:
                    with self.assertRaises(AuthAttemptNotFoundError):
                        await self.answer(attempt_uid, "1234")


class PermissionsTestCase(BaseSignUpTestCase):
    def forbid(self, flag: PermissionFlags) -> None:
        self.caller = dataclasses.replace(
            self.caller, permissions=self.caller.permissions - masks(flag)
        )

    async def test_signing_up_needs_its_permission(self) -> None:
        sign_up_unit = self.project.auth.sign_up
        for factory in (sign_up_unit.op_start, sign_up_unit.op_answer):
            self.assertEqual(
                factory().get_permissions(), masks(AuthSignUpUnit.Flags.CAN_SIGN_UP)
            )
        self.caller = ANONYMOUS
        with self.assertRaises(OperationPermissionsError):
            await self.start(AuthTestingStart(subject="a"))

    async def test_signing_up_by_a_method_needs_its_flag(self) -> None:
        attempt_uid = await self.challenge()
        flag = AuthTestingMethod.Flags.CAN_SIGN_UP
        self.forbid(flag)
        with self.assertRaises(OperationPermissionsError) as error:
            await self.start(AuthTestingStart(subject="b"))
        self.assertEqual(error.exception.required, masks(flag))
        # an attempt of a method closed meanwhile
        with self.assertRaises(OperationPermissionsError):
            await self.answer(attempt_uid, "1234")
        await self.sign_up("c", method="one_step")

    def test_the_toggle_of_the_sign_up_closes_it_by_every_method(self) -> None:
        auth_unit = self.project.auth
        self.assertEqual(
            auth_unit.sign_up.get_anonymous_permissions(),
            masks(AuthSignUpUnit.Flags.CAN_SIGN_UP),
        )
        testing = AuthTestingMethod.Flags
        self.assertEqual(
            auth_unit.methods.get_anonymous_permissions(),
            masks(
                testing.CAN_SIGN_UP | testing.CAN_SIGN_IN,
                OneStepMethod.Flags.CAN_SIGN_UP,
            ),
        )
        self.project.settings.configs.apply({"AUTH_SIGN_UP_ENABLED": False})
        self.assertEqual(auth_unit.sign_up.get_anonymous_permissions(), Permissions())
        self.assertEqual(
            auth_unit.methods.get_anonymous_permissions(), masks(testing.CAN_SIGN_IN)
        )


class ErrorsTestCase(unittest.TestCase):
    def test_an_error_tells_its_message_pickled_too(self) -> None:
        errors: tuple[tuple[Exception, str], ...] = (
            (AuthMethodNotFoundError.for_name("x"), "no method 'x'"),
            (AuthMethodRefusedError.create(), "the method refuses"),
            (
                AuthMethodDeniedError.for_name("x"),
                "the method 'x' is closed to the profile",
            ),
            (
                AuthMethodInvalidError.for_field("password", ("length", "chars")),
                "the password breaks the policies 'length', 'chars'",
            ),
            (
                AuthMethodUnsupportedError.for_flow("sign_in"),
                "the method takes no sign_in",
            ),
            (AuthSecretNotFoundError.for_uid("a1"), "the profile 'a1' has no secret"),
            (AuthAttemptNotFoundError.create(), "no such attempt"),
            (
                AuthIdentityConflictError.for_kind("email"),
                "email: the identifier is bound already",
            ),
            (
                AuthIdentityNotFoundError.for_kind("email"),
                "email: the identifier is not bound",
            ),
            (AuthProfileNotFoundError.for_uid("a1"), "no profile 'a1'"),
            (AuthSignUpRecordNotFoundError.for_uid("a1"), "no sign-up of 'a1'"),
        )
        for error, message in errors:
            with self.subTest(message=message):
                again = pickle.loads(pickle.dumps(error))
                self.assertEqual((str(again), again.args), (message, error.args))
        self.assertEqual(
            str(AuthTransactionError.for_not_begun()), "no transaction is begun"
        )
