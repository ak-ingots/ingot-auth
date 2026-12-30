"""The profiles over gRPC: that of the caller, its hash, the attributes."""

import grpc

from ingot_auth.api import PROFILE_HASH_KEY
from ingot_auth.api.access.groups.v1 import groups_pb2
from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.api.metadata.v1 import metadata_pb2
from ingot_auth.api.profiles.attrs.v1 import attrs_pb2 as profile_attrs_pb2
from ingot_auth.api.profiles.v1 import profiles_pb2
from ingot_auth.api.sessions.v1 import sessions_pb2
from ingot_auth.storages import AuthMembership

from .fixtures import Bearer, GrpcTestCase
from tests import ROOT

NAME = "auth.profiles.display_name"


class ProfilesTestCase(GrpcTestCase):
    async def get_profile(self, bearer: Bearer) -> profiles_pb2.GetOwnProfileResponse:
        return await self.client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )

    async def test_every_reply_tells_the_hash_of_the_profile_of_the_caller(
        self,
    ) -> None:
        client = await self.connect()
        alice = await self.add_user("alice")

        async def read_hash() -> str:
            call = client.auth_sessions.ListOwnSessions(
                sessions_pb2.ListOwnSessionsRequest(), metadata=alice.bearer
            )
            await call
            return str(dict(await call.trailing_metadata())[PROFILE_HASH_KEY])

        before = await self.get_profile(alice.bearer)
        self.assertEqual(await read_hash(), before.hash)
        # a group joined: the caller holds more, its next reply tells another
        operations_unit = self.project.operations
        await operations_unit.runner.run(
            self.project.auth.access.members.op_add,
            AuthMembership(group="auth.sessions.grp_admins", profile_uid=alice.uid),
            operations_unit.create_metadata(caller=ROOT),
        )
        changed = await read_hash()
        self.assertNotEqual(changed, before.hash)
        after = await self.get_profile(alice.bearer)
        self.assertEqual(after.hash, changed)
        self.assertEqual(
            (before.permissions["auth.sessions"], after.permissions["auth.sessions"]),
            (3, 31),
        )
        # by a servicer of gRPC alone too, as those of an application
        eve = await self.add_user("eve", "app.grp_admins")
        listed = client.auth_access_groups.ListGroups(
            groups_pb2.ListGroupsRequest(), metadata=eve.bearer
        )
        await listed
        self.assertIn(PROFILE_HASH_KEY, dict(await listed.trailing_metadata()))
        # a reply refused tells none
        lost = client.auth_sessions.RevokeOwnSession(
            sessions_pb2.RevokeOwnSessionRequest(session_uid="nope"),
            metadata=alice.bearer,
        )
        await self.assert_refused(
            lost,
            grpc.StatusCode.NOT_FOUND,
            "OWN_SESSION_NOT_FOUND",
            {"session_uid": "nope"},
        )
        self.assertNotIn(PROFILE_HASH_KEY, dict(await lost.trailing_metadata()))
        # who has no profile is told none
        call = client.auth_metadata.GetMetadata(metadata_pb2.GetMetadataRequest())
        await call
        self.assertNotIn(PROFILE_HASH_KEY, dict(await call.trailing_metadata()))

    async def test_a_user_sets_its_own_attribute_and_unsets_it(self) -> None:
        client = await self.connect()
        bearer = (await self.add_user("alice")).bearer
        set_own = client.auth_profiles_attrs.SetOwnAttr
        value = attrs_pb2.AttrValue(name=NAME, str_value="Alice")
        # a value of no variant unsets it
        for given, kept in ((value, [value]), (attrs_pb2.AttrValue(name=NAME), [])):
            request = profile_attrs_pb2.SetOwnAttrRequest(value=given)
            await set_own(request, metadata=bearer)
            profile = await self.get_profile(bearer)
            self.assertEqual(list(profile.attr_values), kept)
        for wrong, code, reason, metadata in (
            (
                attrs_pb2.AttrValue(name="auth.profiles.avatar", str_value="x"),
                grpc.StatusCode.NOT_FOUND,
                "ATTR_NOT_FOUND",
                {"name": "auth.profiles.avatar"},
            ),
            (
                attrs_pb2.AttrValue(name=NAME, int_value=7),
                grpc.StatusCode.INVALID_ARGUMENT,
                "ATTR_INVALID",
                {"attr": NAME, "reason": "kind"},
            ),
            (
                attrs_pb2.AttrValue(name=NAME, decimal_value="NaN"),
                grpc.StatusCode.INVALID_ARGUMENT,
                "ATTR_VALUE_INVALID",
                {"name": NAME},
            ),
        ):
            with self.subTest(reason):
                request = profile_attrs_pb2.SetOwnAttrRequest(value=wrong)
                await self.assert_refused(
                    set_own(request, metadata=bearer), code, reason, metadata
                )

    async def test_the_attribute_of_another_is_set_by_who_may(self) -> None:
        client = await self.connect()
        alice = await self.add_user("alice")
        admin = await self.add_user("eve", "app.grp_admins")
        value = attrs_pb2.AttrValue(name=NAME, str_value="Al")
        request = profile_attrs_pb2.SetAttrRequest(profile_uid=alice.uid, value=value)
        set_attr = client.auth_profiles_attrs.SetAttr
        await self.assert_refused(
            set_attr(request, metadata=alice.bearer),
            grpc.StatusCode.PERMISSION_DENIED,
            "PERMISSION_DENIED",
        )
        await set_attr(request, metadata=admin.bearer)
        profile = await self.get_profile(alice.bearer)
        self.assertEqual(list(profile.attr_values), [value])
