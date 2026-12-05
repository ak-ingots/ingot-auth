"""The profiles over gRPC: the hash of the caller."""

from ingot_auth.api.metadata.v1 import metadata_pb2
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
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
