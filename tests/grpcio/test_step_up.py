"""The step-up over gRPC: the proofs, the PIN."""

import grpc
from ingot_grpcio.grpc.errors import GrpcError

from ingot_auth.api.metadata.v1 import metadata_pb2
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.api.profiles.tags.v1 import (
    tags_pb2 as profile_tags_pb2,
)
from ingot_auth.api.profiles.v1 import profiles_pb2
from ingot_auth.api.step_up.pin.v1 import pin_pb2
from ingot_auth.api.step_up.v1 import step_up_pb2
from ingot_auth.storages import (
    AuthMembership,
)


from .fixtures import GrpcTestCase, TstPinProject, TstStepUpProject


class StepUpTestCase(GrpcTestCase):
    async def test_a_client_proves_a_deletion_by_a_kind_it_has(self) -> None:
        client = await self.connect(TstStepUpProject)
        password = "pass word pass word"
        nickname = client.auth_methods_nickname
        signed_up = (
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(nickname="Alice", password=password)
            )
        ).result.signed_up
        token = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(nickname="alice", password=password)
            )
        ).result.signed_in.token
        await self.project.auth.storage.access.members.add(
            AuthMembership(group="app.grp_tag_admins", profile_uid=signed_up.uid)
        )
        bearer = [("authorization", f"Bearer {token}")]
        # the kinds of the project, then those the user has set up
        metadata = await client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest()
        )
        profile = await client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        set_up = {kind.name for kind in profile.step_up.kinds}
        kinds = [kind.name for kind in metadata.step_up.kinds if kind.name in set_up]
        self.assertEqual(kinds, ["password"])
        tags = client.auth_profiles_tags
        await tags.CreateTag(
            profile_tags_pb2.CreateTagRequest(
                tag=profile_tags_pb2.Tag(uid=1, name="beta")
            ),
            metadata=bearer,
        )
        # a client that did not know: told what to give, none counted
        with self.assertRaises(GrpcError) as error:
            await tags.DeleteTag(
                profile_tags_pb2.DeleteTagRequest(uid=1), metadata=bearer
            )
        self.assertEqual(
            (error.exception.code, error.exception.reason, error.exception.metadata),
            (
                grpc.StatusCode.PERMISSION_DENIED,
                "PROOF_REQUIRED",
                {"accepted": "password"},
            ),
        )
        wrong = step_up_pb2.Proof(password=step_up_pb2.PasswordProof(password="x"))
        with self.assertRaises(GrpcError) as error:
            await tags.DeleteTag(
                profile_tags_pb2.DeleteTagRequest(uid=1, proof=wrong), metadata=bearer
            )
        self.assertEqual(
            (error.exception.code, error.exception.reason),
            (grpc.StatusCode.PERMISSION_DENIED, "PROOF_REFUSED"),
        )
        # the same call, proved by the kind the user picked
        proof = step_up_pb2.Proof(password=step_up_pb2.PasswordProof(password=password))
        await tags.DeleteTag(
            profile_tags_pb2.DeleteTagRequest(uid=1, proof=proof), metadata=bearer
        )
        listed = await tags.ListTags(
            profile_tags_pb2.ListTagsRequest(), metadata=bearer
        )
        self.assertEqual(list(listed.tags), [])

    async def test_a_client_sets_a_pin_and_proves_by_it(self) -> None:
        client = await self.connect(TstPinProject)
        password = "pass word pass word"
        nickname = client.auth_methods_nickname
        signed_up = (
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(nickname="Alice", password=password)
            )
        ).result.signed_up
        token = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(nickname="alice", password=password)
            )
        ).result.signed_in.token
        members = self.project.auth.storage.access.members
        for group in ("app.grp_tag_admins", "app.grp_pin_admins"):
            await members.add(AuthMembership(group=group, profile_uid=signed_up.uid))
        bearer = [("authorization", f"Bearer {token}")]
        # the PIN, a kind of the project, with the lengths it takes
        metadata = await client.auth_metadata.GetMetadata(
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
        pin = client.auth_step_up_pin
        with self.assertRaises(GrpcError) as error:
            await pin.SetOwnPin(pin_pb2.SetOwnPinRequest(pin="12a4"), metadata=bearer)
        self.assertEqual(
            (error.exception.code, error.exception.reason, error.exception.metadata),
            (grpc.StatusCode.INVALID_ARGUMENT, "PIN_INVALID", {"policies": "digits"}),
        )
        # set within the minutes after the sign-in: no proof asked
        await pin.SetOwnPin(pin_pb2.SetOwnPinRequest(pin="2468"), metadata=bearer)
        profile = await client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        self.assertEqual(
            [(kind.name, kind.locked) for kind in profile.step_up.kinds],
            [("password", False), ("pin", False)],
        )
        tags = client.auth_profiles_tags

        async def delete(uid: int, pin_given: str) -> None:
            proof = step_up_pb2.Proof(pin=step_up_pb2.PinProof(pin=pin_given))
            await tags.DeleteTag(
                profile_tags_pb2.DeleteTagRequest(uid=uid, proof=proof),
                metadata=bearer,
            )

        for uid in (1, 2):
            await tags.CreateTag(
                profile_tags_pb2.CreateTagRequest(
                    tag=profile_tags_pb2.Tag(uid=uid, name=f"tag_{uid}")
                ),
                metadata=bearer,
            )
        await delete(1, "2468")
        # five wrong PINs lock it, the right one refused then
        for _ in range(5):
            with self.assertRaises(GrpcError) as error:
                await delete(2, "0000")
            self.assertEqual(error.exception.reason, "PROOF_REFUSED")
        with self.assertRaises(GrpcError) as error:
            await delete(2, "2468")
        self.assertEqual(
            (error.exception.code, error.exception.reason, error.exception.metadata),
            (grpc.StatusCode.PERMISSION_DENIED, "PROOF_LOCKED", {"kind": "pin"}),
        )
        profile = await client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        self.assertIn(
            profiles_pb2.StepUp.Kind(name="pin", locked=True), profile.step_up.kinds
        )
        # set again, unlocked; changed by the old one, deleted by itself
        await pin.SetOwnPin(pin_pb2.SetOwnPinRequest(pin="2468"), metadata=bearer)
        await pin.ChangeOwnPin(
            pin_pb2.ChangeOwnPinRequest(old_pin="2468", new_pin="1357"),
            metadata=bearer,
        )
        await delete(2, "1357")
        await pin.DeleteOwnPin(pin_pb2.DeleteOwnPinRequest(pin="1357"), metadata=bearer)
        await pin.SetOwnPin(pin_pb2.SetOwnPinRequest(pin="2468"), metadata=bearer)
        await pin.ResetPin(
            pin_pb2.ResetPinRequest(profile_uid=signed_up.uid), metadata=bearer
        )
        profile = await client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        self.assertEqual([kind.name for kind in profile.step_up.kinds], ["password"])
