"""The sign-in: a session opened for the profile of what a method verified."""

import dataclasses
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import (
    Caller,
    OperationPermissionsError,
    PermissionFlags,
)
from ingots.puer import Slot

from ingot_auth.__main__ import AuthMemoryProject, AuthMemoryUnit
from ingot_auth.access.strategies import AuthGroupsGrants
from ingot_auth.caches import AuthAttemptNotFoundError
from ingot_auth.contrib.storages.memory import AuthMemoryActivitiesStorage
from ingot_auth.methods import (
    AuthMethodDeniedError,
    AuthMethodRefusedError,
    AuthMethodsUnit,
)
from ingot_auth.project import AuthProject
from ingot_auth.sign_in import (
    AuthAnswerSignInParameters,
    AuthSignedIn,
    AuthSignInChallenge,
    AuthSignInResult,
    AuthSignInUnit,
    AuthStartSignInParameters,
)
from ingot_auth.sign_up import (
    AuthSignUpChallenge,
    AuthSignUpResult,
    AuthStartSignUpParameters,
)
from ingot_auth.testing.methods import AuthTestingMethod, AuthTestingStart

from tests import OWN, OperationsMixin, masks


class TstMethodsUnit(AuthMethodsUnit):
    testing = Slot(AuthTestingMethod)


class TstAuthUnit(AuthMemoryUnit):
    methods = Slot(TstMethodsUnit)


class TstProject(AuthMemoryProject):
    auth = Slot(TstAuthUnit)


class SignInMixin(OperationsMixin):
    """The flows of the testing method, run for the caller of the auth."""

    project: AuthProject

    async def start_sign_up(self, start: AuthTestingStart) -> AuthSignUpResult:
        parameters = AuthStartSignUpParameters(method="testing", parameters=start)
        result: AuthSignUpResult = await self.run_operation(
            self.project.auth.sign_up.op_start,
            parameters,
            self.project.auth.get_caller(),
        )
        return result

    async def start(
        self, start: AuthTestingStart, caller: Caller | None = None
    ) -> AuthSignInResult:
        parameters = AuthStartSignInParameters(method="testing", parameters=start)
        result: AuthSignInResult = await self.run_operation(
            self.project.auth.sign_in.op_start,
            parameters,
            caller or self.project.auth.get_caller(),
        )
        return result

    async def challenge(self, subject: str, code: str) -> str:
        """Starts a sign-in whose answer is ``code``, giving its attempt."""
        result = await self.start(AuthTestingStart(subject=subject, code=code))
        assert isinstance(result, AuthSignInChallenge) and result.challenge == "code"
        return result.attempt_uid

    async def answer(self, attempt_uid: str, answer: str) -> AuthSignInResult:
        parameters = AuthAnswerSignInParameters(attempt_uid=attempt_uid, answer=answer)
        result: AuthSignInResult = await self.run_operation(
            self.project.auth.sign_in.op_answer,
            parameters,
            self.project.auth.get_caller(),
        )
        return result


class SignInTestCase(SignInMixin, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.project = TstProject()

    async def test_a_profile_signs_in_and_its_token_gives_its_caller(self) -> None:
        await self.start_sign_up(AuthTestingStart(subject="a@b.c"))
        auth_unit = self.project.auth
        uid = await auth_unit.storage.profiles.identities.find_uid("testing", "a@b.c")
        result = await self.start(AuthTestingStart(subject="a@b.c"))
        assert isinstance(result, AuthSignedIn)
        caller = await auth_unit.sessions.authenticate(result.token)
        self.assertEqual((caller.uid, caller.session_uid), (uid, result.session_uid))
        self.assertEqual(
            caller.permissions, masks(AuthTestingMethod.Flags.CAN_SIGN_IN) | OWN
        )
        (session,) = await auth_unit.storage.sessions.get_open(uid)
        self.assertEqual(session.method, "testing")
        self.assertNotIn(result.token, repr(result))

    async def test_a_method_of_two_steps_signs_in_by_the_answer(self) -> None:
        await self.start_sign_up(AuthTestingStart(subject="a@b.c"))
        attempt_uid = await self.challenge("a@b.c", code="1")
        with self.assertRaises(AuthMethodRefusedError):
            await self.answer(attempt_uid, "2")
        self.assertIsInstance(await self.answer(attempt_uid, "1"), AuthSignedIn)

    async def test_a_subject_of_no_profile_is_refused_as_a_wrong_secret(self) -> None:
        with self.assertRaises(AuthMethodRefusedError) as error:
            await self.start(AuthTestingStart(subject="a@b.c"))
        self.assertEqual(error.exception.args, AuthMethodRefusedError.create().args)

    async def test_an_attempt_of_a_sign_up_is_none_of_a_sign_in(self) -> None:
        await self.start_sign_up(AuthTestingStart(subject="a"))
        challenge = await self.start_sign_up(AuthTestingStart(subject="a", code="1"))
        assert isinstance(challenge, AuthSignUpChallenge)
        with self.assertRaises(AuthAttemptNotFoundError):
            await self.answer(challenge.attempt_uid, "1")

    async def test_signing_in_needs_the_flags_of_the_flow_and_the_method(
        self,
    ) -> None:
        await self.start_sign_up(AuthTestingStart(subject="a@b.c"))
        auth_unit = self.project.auth
        needed = masks(AuthSignInUnit.Flags.CAN_SIGN_IN)
        self.assertEqual(auth_unit.sign_in.get_anonymous_permissions(), needed)
        for factory in (auth_unit.sign_in.op_start, auth_unit.sign_in.op_answer):
            self.assertEqual(factory().get_permissions(), needed)
        caller = auth_unit.get_caller()
        flags: tuple[PermissionFlags, ...] = (
            AuthSignInUnit.Flags.CAN_SIGN_IN,
            AuthTestingMethod.Flags.CAN_SIGN_IN,
        )
        for flag in flags:
            with self.subTest(lacking=flag):
                without = dataclasses.replace(
                    caller, permissions=caller.permissions - masks(flag)
                )
                with self.assertRaises(OperationPermissionsError):
                    await self.start(AuthTestingStart(subject="a@b.c"), without)

    async def test_a_profile_without_the_sign_in_of_the_method_is_denied(
        self,
    ) -> None:
        await self.start_sign_up(AuthTestingStart(subject="a@b.c"))
        with mock.patch.object(AuthGroupsGrants, "get_permissions", return_value=OWN):
            with self.assertRaises(AuthMethodDeniedError) as error:
                await self.start(AuthTestingStart(subject="a@b.c"))
        self.assertEqual(error.exception.name, "testing")
        self.assertEqual(
            await self.project.auth.storage.sessions.get_all_open(None, 9), ()
        )

    async def test_a_sign_in_failing_midway_opens_and_evicts_nothing(self) -> None:
        self.project.settings.configs.apply({"AUTH_SESSIONS_MAX": 1})
        await self.start_sign_up(AuthTestingStart(subject="a@b.c"))
        first = await self.start(AuthTestingStart(subject="a@b.c"))
        assert isinstance(first, AuthSignedIn)
        append = AuthMemoryActivitiesStorage._append

        async def fail_last(self: t.Any, kept: t.Any, record: t.Any) -> None:
            if record.action == "sign_in":  # the eviction written by then
                raise OSError
            await append(self, kept, record)

        with mock.patch.object(AuthMemoryActivitiesStorage, "_append", fail_last):
            with self.assertRaises(OSError):
                await self.start(AuthTestingStart(subject="a@b.c"))
        (kept,) = await self.project.auth.storage.sessions.get_all_open(None, 9)
        self.assertEqual(kept.uid, first.session_uid)
        await self.project.auth.sessions.authenticate(first.token)
