import grpc
from ingots.testing import ProjectTestCase

from ingot_auth.api.profiles.tags.v1 import tags_pb2
from ingot_auth.api.step_up.pin.v1 import pin_pb2
from ingot_auth.api.step_up.v1 import step_up_pb2

from .steps import PASSWORD, GameMixin, bear, new_registry_uid


def by_password(password: str) -> step_up_pb2.Proof:
    return step_up_pb2.Proof(password=step_up_pb2.PasswordProof(password=password))


class StepUpScenario(GameMixin, ProjectTestCase):
    async def test_a_manager_proves_a_deletion_by_a_kind_it_has(self) -> None:
        uid, (token,) = await self.new_player()
        await self.operator.run(
            "auth", "access", "members", "add", "auth.profiles.grp_managers", uid
        )
        # what to ask, before the form: the kinds of the game, those it has
        metadata = await self.get_metadata()
        profile = await self.get_own_profile(token)
        set_up = {kind.name for kind in profile.step_up.kinds}
        kinds = [kind.name for kind in metadata.step_up.kinds if kind.name in set_up]
        self.assertEqual(kinds, ["password"])
        tag_uid = new_registry_uid()
        tag = tags_pb2.Tag(uid=tag_uid, name=f"proved_{tag_uid}")
        await self.tags.CreateTag(
            tags_pb2.CreateTagRequest(tag=tag), metadata=bear(token)
        )
        # a client that did not know: told what to give, no failure counted
        error = await self.assert_refused(
            self.tags.DeleteTag(
                tags_pb2.DeleteTagRequest(uid=tag_uid), metadata=bear(token)
            ),
            grpc.StatusCode.PERMISSION_DENIED,
            "PROOF_REQUIRED",
        )
        self.assertEqual(error.metadata, {"accepted": "password,pin"})
        await self.assert_refused(
            self.tags.DeleteTag(
                tags_pb2.DeleteTagRequest(uid=tag_uid, proof=by_password("wrong")),
                metadata=bear(token),
            ),
            grpc.StatusCode.PERMISSION_DENIED,
            "PROOF_REFUSED",
        )
        # the same call, proved: deleted
        await self.tags.DeleteTag(
            tags_pb2.DeleteTagRequest(uid=tag_uid, proof=by_password(PASSWORD)),
            metadata=bear(token),
        )
        listed = await self.tags.ListTags(
            tags_pb2.ListTagsRequest(), metadata=bear(token)
        )
        self.assertNotIn(tag_uid, [tag.uid for tag in listed.tags])

    async def test_the_operator_deletes_on_the_command_line_proving_nothing(
        self,
    ) -> None:
        tag_uid = new_registry_uid()
        await self.operator.run(
            "auth",
            "profiles",
            "tags",
            "create",
            "--uid",
            str(tag_uid),
            "--name",
            f"proved_{tag_uid}",
        )
        await self.operator.run(
            "auth", "profiles", "tags", "delete", "--uid", str(tag_uid)
        )
        listed = await self.operator.run("auth", "profiles", "tags", "list")
        self.assertNotIn(f"proved_{tag_uid}", listed)

    async def test_a_manager_sets_a_pin_and_proves_by_it(self) -> None:
        uid, (token,) = await self.new_player()
        await self.operator.run(
            "auth", "access", "members", "add", "auth.profiles.grp_managers", uid
        )
        metadata = await self.get_metadata()
        pin_kind = [kind for kind in metadata.step_up.kinds if kind.name == "pin"]
        self.assertEqual(
            [(kind.pin.min_length, kind.pin.max_length) for kind in pin_kind], [(4, 8)]
        )
        # right after its sign-in: no proof asked to set it up
        await self.pin.SetOwnPin(
            pin_pb2.SetOwnPinRequest(pin="2468"), metadata=bear(token)
        )
        profile = await self.get_own_profile(token)
        self.assertIn("pin", [kind.name for kind in profile.step_up.kinds])
        tag_uid = new_registry_uid()
        tag = tags_pb2.Tag(uid=tag_uid, name=f"proved_{tag_uid}")
        await self.tags.CreateTag(
            tags_pb2.CreateTagRequest(tag=tag), metadata=bear(token)
        )
        by_pin = step_up_pb2.Proof(pin=step_up_pb2.PinProof(pin="2468"))
        await self.tags.DeleteTag(
            tags_pb2.DeleteTagRequest(uid=tag_uid, proof=by_pin), metadata=bear(token)
        )
        # the operator resets it on the command line: the profile has none
        await self.operator.run("auth", "step-up", "pin", "reset", uid)
        profile = await self.get_own_profile(token)
        self.assertNotIn("pin", [kind.name for kind in profile.step_up.kinds])
