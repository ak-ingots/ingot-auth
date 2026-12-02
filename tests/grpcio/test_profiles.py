"""The profiles over gRPC: their values, the hash of the caller."""

import datetime
import decimal

import grpc
from ingot_grpcio.grpc.errors import GrpcError

from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.contrib.transports.grpcio.base import (
    PROFILE_HASH_KEY,
)
from ingot_auth.contrib.transports.grpcio.attrs import (
    build_attr_value,
    build_attr_value_message,
)
from ingot_auth.api.metadata.v1 import metadata_pb2
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.api.sessions.v1 import sessions_pb2
from ingot_auth.api.profiles.v1 import profiles_pb2
from ingot_auth.profiles import (
    AuthSetProfileTagsParameters,
)
from ingot_auth.storages import (
    AuthAttr,
    AuthAttrType,
    AuthMembership,
    AuthTag,
)


from .fixtures import GrpcTestCase, TstNicknameProject


class ProfilesTestCase(GrpcTestCase):
    async def test_an_operator_sets_the_values_of_a_profile(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        uids, tokens = [], []
        for name in ("Alice", "Eve"):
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
        storage = self.project.auth.storage
        await storage.profiles.tags.create(AuthTag(uid=1, name="beta"))
        await storage.profiles.attrs.create(
            AuthAttr(uid=1, name="first_name", type=AuthAttrType.STR)
        )
        await storage.access.members.add(
            AuthMembership(group="auth.profiles.grp_managers", profile_uid=uids[1])
        )
        bearer = [("authorization", f"Bearer {tokens[1]}")]
        profiles = client.auth_profiles
        await profiles.SetProfileTags(
            profiles_pb2.SetProfileTagsRequest(uid=uids[0], tag_uids=[1]),
            metadata=bearer,
        )
        reply = await profiles.SetProfileAttrValues(
            profiles_pb2.SetProfileAttrValuesRequest(
                uid=uids[0],
                attr_values=[attrs_pb2.AttrValue(attr_uid=1, str_value="Alice")],
            ),
            metadata=bearer,
        )
        self.assertEqual(
            (list(reply.values.tag_uids), list(reply.values.attr_values)),
            ([1], [attrs_pb2.AttrValue(attr_uid=1, str_value="Alice")]),
        )
        with self.assertRaises(GrpcError) as error:
            await profiles.SetProfileTags(
                profiles_pb2.SetProfileTagsRequest(uid=uids[0], tag_uids=[9]),
                metadata=bearer,
            )
        self.assertEqual(
            (error.exception.code, error.exception.reason),
            (grpc.StatusCode.NOT_FOUND, "ITEM_NOT_FOUND"),
        )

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
        await self.project.auth.storage.profiles.tags.create(
            AuthTag(uid=1, name="beta")
        )
        await self.run_as_root(
            self.project.auth.profiles.op_set_tags,
            AuthSetProfileTagsParameters(uid=signed_up.uid, tag_uids=frozenset({1})),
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
        self.assertEqual((list(profile.values.tag_uids), profile.hash), ([1], changed))
        # the anonymous caller has no profile to tell
        metadata_call = client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest()
        )
        await metadata_call
        self.assertNotIn(
            PROFILE_HASH_KEY, dict(await metadata_call.trailing_metadata())
        )

    async def test_every_value_of_an_attr_has_its_message(self) -> None:
        for value in (
            True,
            7,
            decimal.Decimal("1.50"),
            datetime.datetime(2026, 11, 15, tzinfo=datetime.UTC),
            "iPhone",
        ):
            with self.subTest(value=value):
                message = build_attr_value_message(1, value)
                self.assertEqual(build_attr_value(message, "sessions.attrs"), value)
                self.assertIs(
                    type(build_attr_value(message, "sessions.attrs")), type(value)
                )
