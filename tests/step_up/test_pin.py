"""The PIN of the step-up: set by a fresh sign-in, proving, locked, reset."""

import asyncio
import time
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import ANONYMOUS, Caller, OperationPermissionsError
from ingots.puer import Slot

from ingot_auth.__main__ import (
    AuthMemoryProject,
    AuthMemoryUnit,
    AuthMonthlyMemoryStorage,
)
from ingot_auth.callers import AuthNotSignedInError
from ingot_auth.cli import AuthCliUnit, AuthCommandsUnit
from ingot_auth.cli.step_up import AuthStepUpCommandsUnit
from ingot_auth.contrib.storages.memory import (
    AuthMemoryActivitiesStorage,
    AuthMemoryPinsStorage,
    AuthMemoryProfilesStorage,
)
from ingot_auth.policies import AuthLengthConfig
from ingot_auth.step_up import (
    AuthProof,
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

from tests import ROOT, CommandsMixin, find_activities
from tests.methods.test_password import TstScryptHasher
from tests.sessions import MINUTE, NOW, SECOND, ClockFixture
from tests.step_up.test_step_up import (
    ANOTHER,
    RIGHT,
    EveryCallAuthUnit,
    EveryCallProject,
    EveryCallStepUpUnit,
    StepUpFixture,
)

PIN: t.Final = "2468"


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


class PinTestCase(ClockFixture, StepUpFixture):
    """b1, of no password, and a1, both signed in at ``NOW``."""

    project: PinProject

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        await self.set_up(PinProject())
        for uid in ("a1", "b1"):
            await self.project.auth.storage.profiles.create(
                AuthProfile(uid=uid, created_at=NOW)
            )
        self.pin = self.project.auth.step_up.pin

    async def set_pin(
        self, caller: Caller, pin: str = PIN, proof: AuthProof | None = None
    ) -> None:
        parameters = AuthProvedSetOwnPinParameters(pin=pin, proof=proof)
        await self.run_operation(self.pin.op_set_own, parameters, caller)

    async def prove(self, pin: str, caller: Caller | None = None) -> None:
        """Runs a protected operation, by b1 unless told."""
        await self.pay(caller or self.bob, AuthPinProof(pin=pin))

    async def prove_wrong(self, times: int) -> None:
        for _ in range(times):
            with self.assertRaises(AuthProofRefusedError):
                await self.prove("0000")

    async def test_a_pin_proves_the_calls_of_its_user_alone(self) -> None:
        await self.set_pin(self.bob)
        await self.set_pin(self.alice, "1357")
        await self.prove(PIN)
        await self.prove("1357", self.alice)
        for caller, pin in ((self.bob, "1357"), (self.alice, PIN)):
            with self.assertRaises(AuthProofRefusedError):
                await self.prove(pin, caller)

    async def test_the_states_of_the_kinds_take_one_read(self) -> None:
        await self.set_pin(self.bob)
        profiles_unit = self.project.auth.storage.profiles
        with mock.patch.object(
            type(profiles_unit), "get_secrets", side_effect=profiles_unit.get_secrets
        ) as read:
            kinds = await self.project.auth.step_up.get_states("b1")
        self.assertIn(AuthPinProof, kinds)
        read.assert_called_once()  # for every kind, the password and the PIN

    async def test_a_pin_is_set_within_the_seconds_of_the_sign_in(self) -> None:
        self.project.settings.configs.apply({"AUTH_STEP_UP_SIGN_IN_SECONDS": 60})
        self.now = NOW + 59 * SECOND
        await self.set_pin(self.bob)
        self.now = NOW + 60 * SECOND
        later = await self.sign_in("b1")
        # the sign-in of another session makes this one no fresher
        with self.assertRaises(AuthSignInRequiredError):
            await self.set_pin(self.bob)
        await self.set_pin(later)

    async def test_past_the_sign_in_it_takes_a_proof_the_profile_has(self) -> None:
        self.now = NOW + 10 * MINUTE
        with self.assertRaises(AuthSignInRequiredError):
            await self.set_pin(self.alice)
        with self.assertRaises(AuthProofRefusedError):
            await self.set_pin(self.alice, proof=ANOTHER)
        self.assertFalse(await self.pin.is_configured("a1"))
        await self.set_pin(self.alice, proof=RIGHT)
        await self.prove(PIN, self.alice)

    async def test_a_session_closed_is_no_fresh_sign_in(self) -> None:
        sessions_unit = self.project.auth.sessions
        await sessions_unit.close(
            "b1", self.bob.session_uid, AuthSessionCloseReason.REVOKED
        )
        with self.assertRaises(AuthSignInRequiredError):
            await self.set_pin(self.bob)

    async def test_a_caller_of_no_profile_has_no_pin_of_its_own(self) -> None:
        pin_unit = self.pin
        for factory, parameters in (
            (pin_unit.op_change_own, AuthChangeOwnPinParameters(old="1", new="2")),
            (pin_unit.op_delete_own, AuthDeleteOwnPinParameters(pin="1")),
        ):
            with self.subTest(factory.cls.__name__):
                with self.assertRaises(AuthNotSignedInError):
                    await self.run_operation(factory, parameters, ROOT)
        with self.assertRaises(AuthNotSignedInError):
            await self.set_pin(ROOT)
        with self.assertRaises(OperationPermissionsError):
            await self.set_pin(ANONYMOUS)

    async def test_a_pin_is_of_4_to_8_digits_of_a_keypad(self) -> None:
        for pin, policies in (
            ("12a4", ("digits",)),
            ("١٢٣٤", ("digits",)),  # digits of another script
            ("123", ("length",)),
            ("123456789", ("length",)),
        ):
            with self.subTest(pin=pin):
                with self.assertRaises(AuthPinInvalidError) as caught:
                    await self.set_pin(self.bob, pin)
                self.assertEqual(caught.exception.policies, policies)
                self.assertNotIn(pin, str(caught.exception))
        self.assertFalse(await self.pin.is_configured("b1"))
        for pin in ("1234", "12345678"):
            await self.set_pin(self.bob, pin)
            await self.prove(pin)

    async def test_wrong_pins_lock_it_and_a_new_one_unlocks(self) -> None:
        self.project.settings.configs.apply({"AUTH_STEP_UP_PIN_MAX_FAILURES": 3})
        await self.set_pin(self.bob)
        await self.prove_wrong(2)
        await self.prove(PIN)  # the failures count anew
        await self.prove_wrong(3)
        for pin in (PIN, "0000"):  # the right one tells itself no more
            with self.assertRaises(AuthProofLockedError) as caught:
                await self.prove(pin)
        self.assertIs(caught.exception.kind, AuthPinProof)
        self.assertEqual(str(caught.exception), "the proof is locked: AuthPinProof")
        await self.set_pin(self.bob, "1357")
        await self.prove_wrong(2)
        await self.prove("1357")

    async def test_pins_tried_at_once_are_checked_no_more_than_the_limit(self) -> None:
        self.project.settings.configs.apply({"AUTH_STEP_UP_PIN_MAX_FAILURES": 3})
        await self.set_pin(self.bob)
        pins = self.project.auth.storage.profiles.pins
        get, verify = pins.get, self.pin.hasher.verify
        tried: list[str] = []

        async def get_at_once(uid: str) -> AuthPin:
            pin = await get(uid)
            await asyncio.sleep(0)  # as a server: all read before one counts
            return pin

        def verify_slowly(pin: str, secret: str) -> bool:
            tried.append(pin)
            time.sleep(0.02)
            return verify(pin, secret)

        with (
            mock.patch.object(type(pins), "get", side_effect=get_at_once),
            mock.patch.object(self.pin.hasher, "verify", verify_slowly),
        ):
            outcomes = await asyncio.gather(
                *(self.prove(pin) for pin in (*(f"000{n}" for n in range(9)), PIN)),
                return_exceptions=True,
            )
        self.assertEqual(len(tried), 3)
        kinds = [type(outcome) for outcome in outcomes]
        self.assertEqual(kinds.count(AuthProofRefusedError), 3)
        self.assertEqual(kinds.count(AuthProofLockedError), 7)

    async def test_a_right_pin_whose_client_leaves_is_no_failure(self) -> None:
        self.project.settings.configs.apply({"AUTH_STEP_UP_PIN_MAX_FAILURES": 1})
        await self.set_pin(self.bob)
        verify, pins = self.pin.hasher.verify, self.project.auth.storage.profiles.pins

        def verify_slowly(pin: str, secret: str) -> bool:
            time.sleep(0.05)
            return verify(pin, secret)

        with mock.patch.object(self.pin.hasher, "verify", verify_slowly):
            with self.assertRaises(TimeoutError):
                async with asyncio.timeout(0.01):
                    await self.prove(PIN)
            async with asyncio.timeout(5):
                while (await pins.get("b1")).failures:
                    await asyncio.sleep(0.01)
        await self.prove(PIN)

    async def test_a_right_pin_unlocks_for_the_callers_read_meanwhile(self) -> None:
        self.project.settings.configs.apply({"AUTH_STEP_UP_PIN_MAX_FAILURES": 2})
        sessions_unit = self.project.auth.sessions
        token = (await sessions_unit.open("b1", "nickname")).token
        await self.set_pin(self.bob)
        before = (await sessions_unit.authenticate(token)).profile_hash
        verify, loop = self.pin.hasher.verify, asyncio.get_running_loop()

        async def lock() -> None:
            await self.prove_wrong(1)
            read = await sessions_unit.authenticate(token)
            self.assertNotEqual(read.profile_hash, before)

        def verify_late(pin: str, secret: str) -> bool:
            if pin == PIN:  # a wrong one locks it, and a request reads that
                asyncio.run_coroutine_threadsafe(lock(), loop).result(5)
            return verify(pin, secret)

        with mock.patch.object(self.pin.hasher, "verify", verify_late):
            await self.prove(PIN)
        self.assertEqual((await sessions_unit.authenticate(token)).profile_hash, before)

    async def test_an_old_pin_proves_nothing_once_changed(self) -> None:
        await self.set_pin(self.bob)
        pins = self.project.auth.storage.profiles.pins
        verify, loop = self.pin.hasher.verify, asyncio.get_running_loop()

        async def change() -> None:
            await pins.put("b1", self.pin.hasher.hash("1357"))
            await pins.add_failure("b1")

        def verify_late(pin: str, secret: str) -> bool:
            asyncio.run_coroutine_threadsafe(change(), loop).result(5)
            return verify(pin, secret)

        with mock.patch.object(self.pin.hasher, "verify", verify_late):
            with self.assertRaises(AuthProofRefusedError):
                await self.prove(PIN)
        self.assertEqual((await pins.get("b1")).failures, 1)  # of the new one

    async def test_a_pin_deleted_while_it_is_given_is_not_configured(self) -> None:
        await self.set_pin(self.bob)
        pins = self.project.auth.storage.profiles.pins
        get = pins.get

        async def get_last(uid: str) -> AuthPin:
            pin = await get(uid)
            await pins.delete(uid)
            return pin

        with (
            mock.patch.object(type(pins), "get", side_effect=get_last),
            self.assertRaises(AuthProofNotConfiguredError),
        ):
            await self.pin.verify(self.bob, AuthPinProof(pin=PIN))

    async def test_the_failures_of_every_operation_count_together(self) -> None:
        self.project.settings.configs.apply({"AUTH_STEP_UP_PIN_MAX_FAILURES": 3})
        await self.set_pin(self.bob)
        change = AuthChangeOwnPinParameters(old="0000", new="1357")
        delete = AuthDeleteOwnPinParameters(pin="0000")
        await self.prove_wrong(1)
        for factory, parameters in (
            (self.pin.op_change_own, change),
            (self.pin.op_delete_own, delete),
        ):
            with self.assertRaises(AuthProofRefusedError):
                await self.run_operation(factory, parameters, self.bob)
        with self.assertRaises(AuthProofLockedError):
            await self.prove(PIN)

    async def test_a_pin_is_changed_by_the_old_one(self) -> None:
        change = AuthChangeOwnPinParameters(old=PIN, new="1357")
        with self.assertRaises(AuthProofNotConfiguredError):
            await self.run_operation(self.pin.op_change_own, change, self.bob)
        await self.set_pin(self.bob)
        await self.run_operation(self.pin.op_change_own, change, self.bob)
        await self.prove("1357")
        with self.assertRaises(AuthProofRefusedError):
            await self.prove(PIN)

    async def test_a_pin_is_deleted_by_itself(self) -> None:
        await self.set_pin(self.bob)
        delete = AuthDeleteOwnPinParameters(pin=PIN)
        await self.run_operation(self.pin.op_delete_own, delete, self.bob)
        with self.assertRaises(AuthProofNotConfiguredError):
            await self.prove(PIN)

    async def test_an_operator_resets_a_pin(self) -> None:
        await self.set_pin(self.bob)
        reset, parameters = self.pin.op_reset, AuthResetPinParameters(profile_uid="b1")
        with self.assertRaises(OperationPermissionsError):
            await self.run_operation(reset, parameters, self.bob)
        await self.run_operation(reset, parameters)
        self.assertFalse(await self.pin.is_configured("b1"))
        with self.assertRaises(AuthProfileNotFoundError):
            await self.run_operation(reset, AuthResetPinParameters(profile_uid="x9"))

    async def test_the_caller_tells_each_change_of_the_state_of_a_pin(self) -> None:
        # by its hash: a client reads the profile again once it changes
        self.project.settings.configs.apply({"AUTH_STEP_UP_PIN_MAX_FAILURES": 1})
        sessions_unit = self.project.auth.sessions
        token = (await sessions_unit.open("b1", "nickname")).token

        async def get_hash() -> str:
            return (await sessions_unit.authenticate(token)).profile_hash

        none = await get_hash()
        await self.set_pin(self.bob)
        is_set = await get_hash()
        await self.prove_wrong(1)
        locked = await get_hash()
        self.assertEqual(len({none, is_set, locked}), 3)
        await self.set_pin(self.bob)
        self.assertEqual(await get_hash(), is_set)
        await self.run_operation(
            self.pin.op_delete_own, AuthDeleteOwnPinParameters(pin=PIN), self.bob
        )
        self.assertEqual(await get_hash(), none)

    async def test_the_changes_of_a_pin_are_recorded(self) -> None:
        await self.set_pin(self.bob)
        await self.set_pin(self.bob, "1357")
        await self.run_operation(
            self.pin.op_delete_own, AuthDeleteOwnPinParameters(pin="1357"), self.bob
        )
        query = AuthActivityQuery(entity_type="auth.step_up.pin", entity_uid="b1")
        records = await find_activities(self.project, query)
        self.assertEqual(
            [record.action for record in reversed(records)],
            [
                AuthActivityAction.CREATE,
                AuthActivityAction.UPDATE,
                AuthActivityAction.DELETE,
            ],
        )

    async def test_a_change_not_recorded_changes_nothing(self) -> None:
        delete = AuthDeleteOwnPinParameters(pin=PIN)
        failing = mock.patch.object(
            AuthMemoryActivitiesStorage, "_append", side_effect=OSError
        )
        with failing, self.assertRaises(OSError):
            await self.set_pin(self.bob)
        self.assertFalse(await self.pin.is_configured("b1"))
        await self.set_pin(self.bob)
        with failing, self.assertRaises(OSError):
            await self.run_operation(self.pin.op_delete_own, delete, self.bob)
        await self.prove(PIN)

    async def test_no_pin_goes_into_the_logs(self) -> None:
        with self.assertLogs("ingots.defaults.operations", "DEBUG") as logs:
            await self.set_pin(self.bob, "24682468")
            await self.prove("24682468")
            await self.run_operation(
                self.pin.op_change_own,
                AuthChangeOwnPinParameters(old="24682468", new="13571357"),
                self.bob,
            )
            await self.run_operation(
                self.pin.op_delete_own,
                AuthDeleteOwnPinParameters(pin="13571357"),
                self.bob,
            )
        shown = "\n".join(logs.output)
        self.assertIn("AuthChangeOwnPinParameters()", shown)
        for pin in ("24682468", "13571357"):
            self.assertNotIn(pin, shown)

    async def test_the_metadata_tells_the_lengths_of_a_pin(self) -> None:
        metadata = await self.run_operation(self.project.auth.metadata.op_get, None)
        self.assertEqual(metadata.step_up.pin_lengths, AuthLengthConfig(min=4, max=8))
        digits = DigitsProject()  # kept: an entity holds its project weakly
        self.assertIsNone(digits.auth.step_up.pin.get_lengths())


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


class PinCommandsTestCase(CommandsMixin, unittest.TestCase):
    PROJECT = CliProject

    def test_an_operator_resets_a_pin_on_the_command_line(self) -> None:
        reset = ("auth", "step-up", "pin", "reset")
        self.assertEqual(self.run_project(*reset, "a1")[0], 0)
        with self.assertLogs("ingots.puer.runner", "ERROR") as logs:
            self.assertEqual(self.run_project(*reset, "x9")[0], 1)
        self.assertIn("'x9'", logs.records[0].getMessage())
