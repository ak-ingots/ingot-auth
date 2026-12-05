import grpc
from ingots.testing import ProjectTestCase

from ingot_auth.api.step_up.pin.v1 import pin_pb2
from ingot_auth.api.step_up.v1 import step_up_pb2

from .steps import PASSWORD, GameMixin, bear


def by_password(password: str) -> step_up_pb2.Proof:
    return step_up_pb2.Proof(password=step_up_pb2.PasswordProof(password=password))


def by_pin(pin: str) -> step_up_pb2.Proof:
    return step_up_pb2.Proof(pin=step_up_pb2.PinProof(pin=pin))


class StepUpScenario(GameMixin, ProjectTestCase):
    async def test_a_player_proves_a_call_by_a_kind_it_has(self) -> None:
        _, (token,) = await self.new_player()
        # what to ask, before the form: the kinds of the game, those it has
        metadata = await self.get_metadata()
        profile = await self.get_own_profile(token)
        set_up = {kind.name for kind in profile.step_up.kinds}
        kinds = [kind.name for kind in metadata.step_up.kinds if kind.name in set_up]
        self.assertEqual(kinds, ["password"])
        # a client that did not know: told what to give, no failure counted
        error = await self.assert_refused(
            self.pin.SetOwnPin(
                pin_pb2.SetOwnPinRequest(pin="2468"), metadata=bear(token)
            ),
            grpc.StatusCode.PERMISSION_DENIED,
            "PROOF_REQUIRED",
        )
        self.assertEqual(error.metadata, {"accepted": "password,pin"})
        await self.assert_refused(
            self.pin.SetOwnPin(
                pin_pb2.SetOwnPinRequest(pin="2468", proof=by_password("wrong")),
                metadata=bear(token),
            ),
            grpc.StatusCode.PERMISSION_DENIED,
            "PROOF_REFUSED",
        )
        # the same call, proved: set
        await self.pin.SetOwnPin(
            pin_pb2.SetOwnPinRequest(pin="2468", proof=by_password(PASSWORD)),
            metadata=bear(token),
        )
        profile = await self.get_own_profile(token)
        self.assertIn("pin", [kind.name for kind in profile.step_up.kinds])

    async def test_a_player_sets_a_pin_and_proves_by_it(self) -> None:
        uid, (token,) = await self.new_player()
        metadata = await self.get_metadata()
        pin_kind = [kind for kind in metadata.step_up.kinds if kind.name == "pin"]
        self.assertEqual(
            [(kind.pin.min_length, kind.pin.max_length) for kind in pin_kind], [(4, 8)]
        )
        await self.pin.SetOwnPin(
            pin_pb2.SetOwnPinRequest(pin="2468", proof=by_password(PASSWORD)),
            metadata=bear(token),
        )
        # set again, proved by itself
        await self.pin.SetOwnPin(
            pin_pb2.SetOwnPinRequest(pin="1357", proof=by_pin("2468")),
            metadata=bear(token),
        )
        # the operator resets it on the command line: the profile has none
        await self.operator.run("auth", "step-up", "pin", "reset", uid)
        profile = await self.get_own_profile(token)
        self.assertNotIn("pin", [kind.name for kind in profile.step_up.kinds])
