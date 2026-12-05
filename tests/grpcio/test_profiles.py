"""The profiles over gRPC: the hash of the caller."""

from ingot_grpcio.grpc.errors import GrpcError

from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.api.metadata.v1 import metadata_pb2
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.api.profiles.attrs.v1 import attrs_pb2 as profile_attrs_pb2
from ingot_auth.api.profiles.v1 import profiles_pb2
from ingot_auth.api.sessions.v1 import sessions_pb2
from ingot_auth.contrib.transports.grpcio.base import (
    PROFILE_HASH_KEY,
)
from ingot_auth.storages import (
    AuthMembership,
)

from .fixtures import GrpcTestCase, TstNicknameProject


class ProfilesTestCase(GrpcTestCase):
    async def test_every_reply_tells_the_hash_of_the_profile(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        signed_up = (
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(
                    nickname="Alice", password="pass word pass word"
                )
            )
        ).result.signed_up
        signed_in = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(
                    nickname="alice", password="pass word pass word"
                )
            )
        ).result.signed_in
        bearer = [("authorization", f"Bearer {signed_in.token}")]
        call = client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        profile = await call
        told = dict(await call.trailing_metadata())[PROFILE_HASH_KEY]
        self.assertEqual(told, profile.hash)
        self.assertEqual(dict(profile.permissions)["auth.profiles"], 2)
        # a group joined: the permissions change, the callers forgotten
        await self.run_as_root(
            self.project.auth.access.members.op_add,
            AuthMembership(group="auth.sessions.grp_admins", profile_uid=signed_up.uid),
        )
        sessions_call = client.auth_sessions.ListOwnSessions(
            sessions_pb2.ListOwnSessionsRequest(), metadata=bearer
        )
        await sessions_call
        changed = dict(await sessions_call.trailing_metadata())[PROFILE_HASH_KEY]
        self.assertNotEqual(changed, told)
        profile = await client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        self.assertEqual(
            (dict(profile.permissions)["auth.sessions"] & 28, profile.hash),
            (28, changed),
        )
        # the anonymous caller has no profile to tell
        metadata_call = client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest()
        )
        await metadata_call
        self.assertNotIn(
            PROFILE_HASH_KEY, dict(await metadata_call.trailing_metadata())
        )

    async def test_a_user_sets_its_own_attribute_and_reads_it(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        await nickname.SignUp(
            nickname_pb2.SignUpRequest(nickname="Alice", password="pass word pass word")
        )
        signed_in = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(
                    nickname="alice", password="pass word pass word"
                )
            )
        ).result.signed_in
        bearer = [("authorization", f"Bearer {signed_in.token}")]
        name = "auth.profiles.display_name"
        metadata = await client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest()
        )
        self.assertEqual(
            list(metadata.profile_attrs),
            [
                attrs_pb2.AttrInfo(
                    name=name,
                    kind=attrs_pb2.ATTR_KIND_STR,
                    purpose=attrs_pb2.ATTR_PURPOSE_FUNCTIONAL,
                )
            ],
        )
        attrs = client.auth_profiles_attrs
        value = attrs_pb2.AttrValue(name=name, str_value="Alice")
        await attrs.SetOwnAttr(
            profile_attrs_pb2.SetOwnAttrRequest(value=value), metadata=bearer
        )
        profile = await client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        self.assertEqual(list(profile.attr_values), [value])
        for request, reason, error_metadata in (
            (
                attrs_pb2.AttrValue(name="auth.profiles.avatar", str_value="x"),
                "ATTR_NOT_FOUND",
                {"name": "auth.profiles.avatar"},
            ),
            (
                attrs_pb2.AttrValue(name=name, int_value=7),
                "ATTR_INVALID",
                {"attr": name, "reason": "kind"},
            ),
            (
                attrs_pb2.AttrValue(name=name, decimal_value="NaN"),
                "ATTR_VALUE_INVALID",
                {"name": name},
            ),
        ):
            with self.assertRaises(GrpcError) as error:
                await attrs.SetOwnAttr(
                    profile_attrs_pb2.SetOwnAttrRequest(value=request), metadata=bearer
                )
            self.assertEqual(
                (error.exception.reason, error.exception.metadata),
                (reason, error_metadata),
            )
        # a value of no variant unsets it
        await attrs.SetOwnAttr(
            profile_attrs_pb2.SetOwnAttrRequest(value=attrs_pb2.AttrValue(name=name)),
            metadata=bearer,
        )
        profile = await client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(), metadata=bearer
        )
        self.assertEqual(list(profile.attr_values), [])

    async def test_the_support_sets_the_attribute_of_another(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        uids, tokens = [], []
        for name in ("Alice", "Bob"):
            uids.append(
                (
                    await nickname.SignUp(
                        nickname_pb2.SignUpRequest(
                            nickname=name, password="pass word pass word"
                        )
                    )
                ).result.signed_up.uid
            )
            tokens.append(
                (
                    await nickname.SignIn(
                        nickname_pb2.SignInRequest(
                            nickname=name, password="pass word pass word"
                        )
                    )
                ).result.signed_in.token
            )
        await self.project.auth.storage.access.members.add(
            AuthMembership(group="app.grp_support", profile_uid=uids[1])
        )
        value = attrs_pb2.AttrValue(name="auth.profiles.display_name", str_value="Al")
        await client.auth_profiles_attrs.SetAttr(
            profile_attrs_pb2.SetAttrRequest(profile_uid=uids[0], value=value),
            metadata=[("authorization", f"Bearer {tokens[1]}")],
        )
        profile = await client.auth_profiles.GetOwnProfile(
            profiles_pb2.GetOwnProfileRequest(),
            metadata=[("authorization", f"Bearer {tokens[0]}")],
        )
        self.assertEqual(list(profile.attr_values), [value])
