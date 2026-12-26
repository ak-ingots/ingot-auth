"""The step-up over gRPC: the proofs of a call, the PIN."""

import grpc

from ingot_auth.api.profiles.v1 import profiles_pb2
from ingot_auth.api.step_up.pin.v1 import pin_pb2
from ingot_auth.api.step_up.v1 import step_up_pb2

from .fixtures import PASSWORD, GrpcTestCase, User

DENIED = grpc.StatusCode.PERMISSION_DENIED


def by_password(password: str) -> step_up_pb2.Proof:
    return step_up_pb2.Proof(password=step_up_pb2.PasswordProof(password=password))


def by_pin(pin: str) -> step_up_pb2.Proof:
    return step_up_pb2.Proof(pin=step_up_pb2.PinProof(pin=pin))


class StepUpTestCase(GrpcTestCase):
    async def set_pin(
        self, user: User, pin: str, proof: step_up_pb2.Proof | None
    ) -> None:
        await self.client.auth_step_up_pin.SetOwnPin(
            pin_pb2.SetOwnPinRequest(pin=pin, proof=proof), metadata=user.bearer
        )

    async def get_kinds(self, user: User) -> list[tuple[str, bool]]:
        """The kinds of the proofs the user has set up, and whether locked."""
        profile = await self.client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=user.bearer
        )
        return [(kind.name, kind.locked) for kind in profile.step_up.kinds]

    async def test_a_call_is_proved_by_a_kind_the_user_has(self) -> None:
        await self.connect()
        alice = await self.add_user("alice")
        self.assertEqual(await self.get_kinds(alice), [("password", False)])
        # a client that did not know is told what to give
        await self.assert_refused(
            self.set_pin(alice, "2468", None),
            DENIED,
            "PROOF_REQUIRED",
            {"accepted": "password,pin"},
        )
        await self.assert_refused(
            self.set_pin(alice, "2468", by_password("wrong")), DENIED, "PROOF_REFUSED"
        )
        await self.set_pin(alice, "2468", by_password(PASSWORD))
        self.assertEqual(
            await self.get_kinds(alice), [("password", False), ("pin", False)]
        )
        await self.set_pin(alice, "1357", by_pin("2468"))
        await self.assert_refused(
            self.set_pin(alice, "9999", by_pin("2468")), DENIED, "PROOF_REFUSED"
        )

    async def test_a_pin_locked_is_told_in_the_profile(self) -> None:
        await self.connect(AUTH_STEP_UP_PIN_MAX_FAILURES="1")
        alice = await self.add_user("alice")
        await self.set_pin(alice, "2468", by_password(PASSWORD))
        await self.assert_refused(
            self.set_pin(alice, "1111", by_pin("0000")), DENIED, "PROOF_REFUSED"
        )
        await self.assert_refused(
            self.set_pin(alice, "1111", by_pin("2468")),
            DENIED,
            "PROOF_LOCKED",
            {"kind": "pin"},
        )
        self.assertEqual(
            await self.get_kinds(alice), [("password", False), ("pin", True)]
        )

    async def test_a_pin_is_changed_and_deleted_by_itself_reset_by_an_admin(
        self,
    ) -> None:
        pin = (await self.connect()).auth_step_up_pin
        alice = await self.add_user("alice")
        admin = await self.add_user("eve", "app.grp_admins")
        await self.set_pin(alice, "2468", by_password(PASSWORD))
        change = pin_pb2.ChangeOwnPinRequest(old_pin="2468", new_pin="1357")
        await pin.ChangeOwnPin(change, metadata=alice.bearer)
        await self.assert_refused(
            pin.ChangeOwnPin(change, metadata=alice.bearer), DENIED, "PROOF_REFUSED"
        )
        await pin.DeleteOwnPin(
            pin_pb2.DeleteOwnPinRequest(pin="1357"), metadata=alice.bearer
        )
        self.assertEqual(await self.get_kinds(alice), [("password", False)])
        await self.set_pin(alice, "2468", by_password(PASSWORD))
        reset = pin_pb2.ResetPinRequest(profile_uid=alice.uid)
        await self.assert_refused(
            pin.ResetPin(reset, metadata=alice.bearer), DENIED, "PERMISSION_DENIED"
        )
        await pin.ResetPin(reset, metadata=admin.bearer)
        self.assertEqual(await self.get_kinds(alice), [("password", False)])
