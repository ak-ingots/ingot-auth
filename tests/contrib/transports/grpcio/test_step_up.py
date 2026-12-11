"""The step-up over gRPC: the proofs, the PIN."""

import grpc
from ingot_grpcio.grpc.errors import GrpcError

from ingot_auth.api.metadata.v1 import metadata_pb2
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.api.profiles.v1 import profiles_pb2
from ingot_auth.api.step_up.pin.v1 import pin_pb2
from ingot_auth.api.step_up.v1 import step_up_pb2
from ingot_auth.storages import AuthMembership

from .fixtures import GrpcTestCase, TstPinProject

PASSWORD = "pass word pass word"


class StepUpTestCase(GrpcTestCase):
    async def sign_up_and_in(self) -> list[tuple[str, str]]:
        """Alice, a member of the admins of the PINs: her bearer."""
        nickname = self.client.auth_methods_nickname
        signed_up = (
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(nickname="Alice", password=PASSWORD)
            )
        ).result.signed_up
        self.uid = signed_up.uid
        token = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(nickname="alice", password=PASSWORD)
            )
        ).result.signed_in.token
        await self.project.auth.storage.access.members.add(
            AuthMembership(group="app.grp_pin_admins", profile_uid=signed_up.uid)
        )
        return [("authorization", f"Bearer {token}")]

    async def set_pin(
        self, pin: str, bearer: list[tuple[str, str]], proof: step_up_pb2.Proof
    ) -> None:
        await self.client.auth_step_up_pin.SetOwnPin(
            pin_pb2.SetOwnPinRequest(pin=pin, proof=proof), metadata=bearer
        )

    async def test_a_client_proves_a_call_by_a_kind_it_has(self) -> None:
        self.client = await self.connect(TstPinProject)
        bearer = await self.sign_up_and_in()
        # the kinds of the project, then those the user has set up
        metadata = await self.client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest()
        )
        profile = await self.client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        set_up = {kind.name for kind in profile.step_up.kinds}
        kinds = [kind.name for kind in metadata.step_up.kinds if kind.name in set_up]
        self.assertEqual(kinds, ["password"])
        # a client that did not know: told what to give, none counted
        with self.assertRaises(GrpcError) as error:
            await self.client.auth_step_up_pin.SetOwnPin(
                pin_pb2.SetOwnPinRequest(pin="2468"), metadata=bearer
            )
        self.assertEqual(
            (error.exception.code, error.exception.reason, error.exception.metadata),
            (
                grpc.StatusCode.PERMISSION_DENIED,
                "PROOF_REQUIRED",
                {"accepted": "password,pin"},
            ),
        )
        wrong = step_up_pb2.Proof(password=step_up_pb2.PasswordProof(password="x"))
        with self.assertRaises(GrpcError) as error:
            await self.set_pin("2468", bearer, wrong)
        self.assertEqual(
            (error.exception.code, error.exception.reason),
            (grpc.StatusCode.PERMISSION_DENIED, "PROOF_REFUSED"),
        )
        # the same call, proved by the kind the user picked
        right = step_up_pb2.Proof(password=step_up_pb2.PasswordProof(password=PASSWORD))
        await self.set_pin("2468", bearer, right)
        profile = await self.client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        self.assertEqual(
            [(kind.name, kind.locked) for kind in profile.step_up.kinds],
            [("password", False), ("pin", False)],
        )

    async def test_a_client_sets_a_pin_and_proves_by_it(self) -> None:
        self.client = await self.connect(TstPinProject)
        bearer = await self.sign_up_and_in()
        # the PIN, a kind of the project, with the lengths it takes
        metadata = await self.client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest()
        )
        self.assertEqual(
            list(metadata.step_up.kinds),
            [
                metadata_pb2.StepUp.Kind(name="password"),
                metadata_pb2.StepUp.Kind(
                    name="pin",
                    pin=metadata_pb2.StepUp.PinPolicy(min_length=4, max_length=8),
                ),
            ],
        )
        by_password = step_up_pb2.Proof(
            password=step_up_pb2.PasswordProof(password=PASSWORD)
        )
        with self.assertRaises(GrpcError) as error:
            await self.set_pin("12a4", bearer, by_password)
        self.assertEqual(
            (error.exception.code, error.exception.reason, error.exception.metadata),
            (grpc.StatusCode.INVALID_ARGUMENT, "PIN_INVALID", {"policies": "digits"}),
        )
        await self.set_pin("2468", bearer, by_password)

        def by_pin(pin: str) -> step_up_pb2.Proof:
            return step_up_pb2.Proof(pin=step_up_pb2.PinProof(pin=pin))

        # set again, proved by itself
        await self.set_pin("1357", bearer, by_pin("2468"))
        # five wrong PINs lock it, the right one refused then
        for _ in range(5):
            with self.assertRaises(GrpcError) as error:
                await self.set_pin("1111", bearer, by_pin("0000"))
            self.assertEqual(error.exception.reason, "PROOF_REFUSED")
        with self.assertRaises(GrpcError) as error:
            await self.set_pin("1111", bearer, by_pin("1357"))
        self.assertEqual(
            (error.exception.code, error.exception.reason, error.exception.metadata),
            (grpc.StatusCode.PERMISSION_DENIED, "PROOF_LOCKED", {"kind": "pin"}),
        )
        profile = await self.client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        self.assertIn(
            profiles_pb2.StepUp.Kind(name="pin", locked=True), profile.step_up.kinds
        )
        # set again by the password, unlocked; changed by the old one, deleted
        # by itself, reset by an admin
        pin = self.client.auth_step_up_pin
        await self.set_pin("2468", bearer, by_password)
        await pin.ChangeOwnPin(
            pin_pb2.ChangeOwnPinRequest(old_pin="2468", new_pin="1357"),
            metadata=bearer,
        )
        await pin.DeleteOwnPin(pin_pb2.DeleteOwnPinRequest(pin="1357"), metadata=bearer)
        await self.set_pin("2468", bearer, by_password)
        await pin.ResetPin(
            pin_pb2.ResetPinRequest(profile_uid=self.uid), metadata=bearer
        )
        profile = await self.client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        self.assertEqual([kind.name for kind in profile.step_up.kinds], ["password"])
