"""The PIN of the step-up: set by a fresh sign-in, proving, locked, reset."""

import contextlib
import datetime
import io
import typing as t
import unittest
from unittest import mock

from ingots.defaults.cli import CommandRunner
from ingots.defaults.operations import ANONYMOUS, Caller, OperationPermissionsError
from ingots.puer import Slot

from ingot_auth.__main__ import (
    AuthMemoryProject,
    AuthMemoryUnit,
    AuthMonthlyMemoryStorage,
)
from ingot_auth.cli import AuthCliUnit, AuthCommandsUnit
from ingot_auth.cli.step_up import AuthStepUpCommandsUnit
from ingot_auth.contrib.storages.memory import (
    AuthMemoryPinsStorage,
    AuthMemoryProfilesStorage,
)
from ingot_auth.policies import AuthLengthConfig
from ingot_auth.step_up import (
    AuthPasswordProof,
    AuthProofLockedError,
    AuthProofNotConfiguredError,
    AuthProofRefusedError,
    AuthSignInRequiredError,
    AuthStepUpUnit,
)
from ingot_auth.step_up.pin import (
    AuthChangeOwnPinParameters,
    AuthDeleteOwnPinParameters,
    AuthPinDigitsPolicy,
    AuthPinInvalidError,
    AuthPinProof,
    AuthPinSetPolicies,
    AuthPinUnit,
    AuthProvedSetOwnPinParameters,
    AuthResetPinParameters,
)
from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthPin,
    AuthProfile,
    AuthProfileNotFoundError,
    AuthSessionCloseReason,
)

from tests import QUIET, ROOT, find_activities
from tests.methods.test_password import TstScryptHasher
from tests.step_up.test_step_up import (
    PASSWORD,
    EveryCallAuthUnit,
    EveryCallProject,
    EveryCallStepUpUnit,
    StepUpFixture,
)

PIN: t.Final = "2468"
NOW: t.Final = datetime.datetime(2026, 12, 1, 12, tzinfo=datetime.UTC)


class TstPinUnit(AuthPinUnit):
    hasher = Slot(TstScryptHasher)


class PinStepUpUnit(EveryCallStepUpUnit):
    pin = Slot(TstPinUnit)


class PinAuthUnit(EveryCallAuthUnit):
    step_up = Slot(PinStepUpUnit)


class PinProject(EveryCallProject):
    """Proved every call, by the password, a code or a PIN."""

    auth = Slot(PinAuthUnit)


class DigitsPinUnit(TstPinUnit):
    policies_set = AuthPinSetPolicies(AuthPinDigitsPolicy)


class DigitsStepUpUnit(EveryCallStepUpUnit):
    pin = Slot(DigitsPinUnit)


class DigitsAuthUnit(EveryCallAuthUnit):
    step_up = Slot(DigitsStepUpUnit)


class DigitsProject(EveryCallProject):
    """A PIN of any length: no policy of a length in its group."""

    auth = Slot(DigitsAuthUnit)


class PinTestCase(StepUpFixture):
    project: PinProject

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.now = NOW
        sessions = PinProject.auth.cls.sessions.cls
        self.enterContext(mock.patch.object(sessions, "_get_now", lambda _: self.now))
        await self.set_up(PinProject())
        for uid in ("a1", "b1"):
            await self.project.auth.storage.profiles.create(
                AuthProfile(uid=uid, created_at=NOW)
            )
        self.pin = self.project.auth.step_up.pin

    async def run_as(self, factory: t.Any, parameters: t.Any, caller: Caller) -> t.Any:
        operations = self.project.operations
        metadata = operations.create_metadata(caller=caller)
        return await operations.run(factory, parameters, metadata)

    async def set_pin(
        self, caller: Caller, pin: str = PIN, proof: t.Any = None
    ) -> None:
        parameters = AuthProvedSetOwnPinParameters(pin=pin, proof=proof)
        await self.run_as(self.pin.op_set_own, parameters, caller)

    async def test_a_pin_is_set_by_a_fresh_sign_in_and_proves(self) -> None:
        await self.set_pin(self.bob)
        profiles = self.project.auth.storage.profiles
        with mock.patch.object(
            type(profiles), "get_secrets", side_effect=profiles.get_secrets
        ) as read:
            kinds = await self.project.auth.step_up.get_states("b1")
        self.assertIn(AuthPinProof, kinds)
        read.assert_called_once()  # for every kind, the password and the PIN
        self.assertEqual(await self.pay(self.bob, AuthPinProof(pin=PIN)), "paid o1")
        with self.assertRaises(AuthProofRefusedError):
            await self.pay(self.bob, AuthPinProof(pin="0000"))

    async def test_past_the_sign_in_it_takes_a_proof_the_profile_has(self) -> None:
        self.now = NOW + datetime.timedelta(minutes=10)
        with self.assertRaises(AuthSignInRequiredError):
            await self.set_pin(self.bob)
        with self.assertRaises(AuthSignInRequiredError):
            await self.set_pin(self.alice)
        await self.set_pin(self.alice, proof=AuthPasswordProof(password=PASSWORD))
        self.assertTrue(await self.pin.is_configured("a1"))
        bob = await self.sign_in("b1")  # a fresh sign-in, again
        await self.set_pin(bob)

    async def test_a_session_closed_is_no_fresh_sign_in(self) -> None:
        sessions = self.project.auth.sessions
        await sessions.close("b1", self.bob.session_uid, AuthSessionCloseReason.REVOKED)
        with self.assertRaises(AuthSignInRequiredError):
            await self.set_pin(self.bob)

    async def test_a_caller_of_no_profile_has_no_pin_of_its_own(self) -> None:
        with self.assertRaises(AuthProfileNotFoundError):
            await self.set_pin(ROOT)

    async def test_a_pin_out_of_its_policies_is_refused(self) -> None:
        for pin, policies in (("12a4", ("digits",)), ("123", ("length",))):
            with self.subTest(pin=pin):
                with self.assertRaises(AuthPinInvalidError) as caught:
                    await self.set_pin(self.bob, pin)
                self.assertEqual(caught.exception.policies, policies)
                self.assertNotIn(pin, str(caught.exception))
        self.assertFalse(await self.pin.is_configured("b1"))

    async def test_wrong_pins_lock_it_and_a_new_one_unlocks(self) -> None:
        await self.set_pin(self.bob)
        pins = self.project.auth.storage.profiles.pins
        with self.assertRaises(AuthProofRefusedError):
            await self.pay(self.bob, AuthPinProof(pin="0000"))
        self.assertEqual((await pins.get("b1")).failures, 1)
        await self.pay(self.bob, AuthPinProof(pin=PIN))
        self.assertEqual((await pins.get("b1")).failures, 0)
        for _ in range(5):
            with self.assertRaises(AuthProofRefusedError):
                await self.pay(self.bob, AuthPinProof(pin="0000"))
        with self.assertRaises(AuthProofLockedError) as caught:
            await self.pay(self.bob, AuthPinProof(pin=PIN))
        self.assertIs(caught.exception.kind, AuthPinProof)
        self.assertEqual(str(caught.exception), "the proof is locked: AuthPinProof")
        await self.set_pin(self.bob, "1357")
        self.assertEqual(await self.pay(self.bob, AuthPinProof(pin="1357")), "paid o1")

    async def test_a_pin_is_changed_by_the_old_one(self) -> None:
        await self.set_pin(self.bob)
        change = self.pin.op_change_own
        with self.assertRaises(AuthProofRefusedError):
            await self.run_as(
                change, AuthChangeOwnPinParameters(old="0000", new="1357"), self.bob
            )
        await self.run_as(
            change, AuthChangeOwnPinParameters(old=PIN, new="1357"), self.bob
        )
        with self.assertRaises(AuthProofRefusedError):
            await self.pay(self.bob, AuthPinProof(pin=PIN))
        self.assertEqual(await self.pay(self.bob, AuthPinProof(pin="1357")), "paid o1")
        with self.assertRaises(AuthProofNotConfiguredError):
            await self.run_as(
                change, AuthChangeOwnPinParameters(old=PIN, new="1357"), self.alice
            )

    async def test_a_pin_is_deleted_by_itself(self) -> None:
        await self.set_pin(self.bob)
        delete = self.pin.op_delete_own
        with self.assertRaises(AuthProofRefusedError):
            await self.run_as(delete, AuthDeleteOwnPinParameters(pin="0000"), self.bob)
        await self.run_as(delete, AuthDeleteOwnPinParameters(pin=PIN), self.bob)
        self.assertFalse(await self.pin.is_configured("b1"))
        with self.assertRaises(AuthProofNotConfiguredError):
            await self.pay(self.bob, AuthPinProof(pin=PIN))

    async def test_an_operator_resets_a_pin(self) -> None:
        await self.set_pin(self.bob)
        reset = self.pin.op_reset
        await self.run_as(reset, AuthResetPinParameters(profile_uid="b1"), ROOT)
        self.assertFalse(await self.pin.is_configured("b1"))
        with self.assertRaises(AuthProfileNotFoundError):
            await self.run_as(reset, AuthResetPinParameters(profile_uid="x9"), ROOT)
        with self.assertRaises(OperationPermissionsError):
            await self.run_as(reset, AuthResetPinParameters(profile_uid="b1"), self.bob)

    async def test_a_signed_in_user_manages_its_own_pin_alone(self) -> None:
        domain = "auth.step_up.pin"
        self.assertEqual(self.bob.permissions[domain], AuthPinUnit.Flags.CAN_MANAGE_OWN)
        with self.assertRaises(OperationPermissionsError):
            await self.set_pin(ANONYMOUS)

    async def test_the_metadata_tells_the_lengths_of_a_pin(self) -> None:
        operations = self.project.operations
        metadata = await operations.run(
            self.project.auth.metadata.op_get,
            None,
            operations.create_metadata(caller=ROOT),
        )
        self.assertEqual(metadata.step_up.pin_lengths, AuthLengthConfig(min=4, max=8))
        digits = DigitsProject()  # kept: an entity holds its project weakly
        self.assertIsNone(digits.auth.step_up.pin.get_lengths())

    async def test_the_changes_of_a_pin_are_recorded(self) -> None:
        await self.set_pin(self.bob)
        await self.set_pin(self.bob, "1357")
        await self.run_as(
            self.pin.op_delete_own, AuthDeleteOwnPinParameters(pin="1357"), self.bob
        )
        records = await find_activities(
            self.project,
            AuthActivityQuery(entity_type="auth.step_up.pin", entity_uid="b1"),
        )
        self.assertEqual(
            [record.action for record in reversed(records)],
            [
                AuthActivityAction.CREATE,
                AuthActivityAction.UPDATE,
                AuthActivityAction.DELETE,
            ],
        )


class SeededPinsStorage(AuthMemoryPinsStorage):
    def __init__(self) -> None:
        super().__init__()
        self._pins["a1"] = AuthPin(secret="a hash")


class SeededProfilesStorage(AuthMemoryProfilesStorage):
    pins = Slot(SeededPinsStorage)

    def __init__(self) -> None:
        super().__init__()
        self._profiles["a1"] = AuthProfile(uid="a1", created_at=NOW)


class SeededStorage(AuthMonthlyMemoryStorage):
    profiles = Slot(SeededProfilesStorage)


class CliStepUpUnit(AuthStepUpUnit):
    pin = Slot(TstPinUnit)


class CliAuthUnit(AuthMemoryUnit):
    storage = Slot(SeededStorage)
    step_up = Slot(CliStepUpUnit)


class CliAuthCommandsUnit(AuthCommandsUnit):
    step_up = Slot(AuthStepUpCommandsUnit)


class CliUnit(AuthCliUnit):
    auth = Slot(CliAuthCommandsUnit)


class CliProject(AuthMemoryProject):
    auth = Slot(CliAuthUnit)
    cli = Slot(CliUnit)


class PinCommandsTestCase(unittest.TestCase):
    def run_project(self, *argv: str) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return CommandRunner(CliProject, [*QUIET, *argv]).run()

    def test_an_operator_resets_a_pin_on_the_command_line(self) -> None:
        self.assertEqual(self.run_project("auth", "step-up", "pin", "reset", "a1"), 0)
        with self.assertLogs("ingots.puer.runner", "ERROR") as logs:
            code = self.run_project("auth", "step-up", "pin", "reset", "x9")
        self.assertEqual(code, 1)
        self.assertIn("'x9'", logs.records[0].getMessage())
