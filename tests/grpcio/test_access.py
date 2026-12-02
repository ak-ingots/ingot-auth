"""The groups and the members over gRPC."""

import grpc
from ingot_grpcio.grpc.errors import GrpcError

from ingot_auth.api.access.groups.v1 import (
    groups_pb2,
)
from ingot_auth.api.access.members.v1 import (
    members_pb2,
)
from ingot_auth.api.profiles.attrs.v1 import (
    attrs_pb2 as profile_attrs_pb2,
)
from ingot_auth.api.profiles.tags.v1 import (
    tags_pb2 as profile_tags_pb2,
)
from ingot_auth.api.sessions.attrs.v1 import (
    attrs_pb2 as session_attrs_pb2,
)
from ingot_auth.api.sessions.presets.v1 import (
    presets_pb2,
)
from ingot_auth.storages import (
    AuthProfile,
)


from .fixtures import GrpcTestCase, NOW, TstAnonymousProject


class AccessTestCase(GrpcTestCase):
    async def test_the_groups_are_listed_with_their_grants(self) -> None:
        groups = (await self.connect()).auth_access_groups
        reply = await groups.ListGroups(groups_pb2.ListGroupsRequest())
        self.assertEqual(
            list(reply.groups),
            [
                groups_pb2.Group(
                    name="auth.grp_anonymous",
                    permissions={
                        "auth.metadata": 1,
                        "auth.sign_in": 1,
                        "auth.sign_up": 1,
                    },
                ),
                groups_pb2.Group(
                    name="auth.grp_signed_in",
                    permissions={
                        "auth.methods.password": 1,
                        "auth.profiles": 2,
                        "auth.sessions": 3,
                    },
                ),
                groups_pb2.Group(
                    name="auth.grp_system",
                    permissions={"auth.sessions": 16},
                ),
                groups_pb2.Group(
                    name="auth.profiles.grp_consumers",
                    permissions={"auth.profiles.attrs": 2, "auth.profiles.tags": 2},
                ),
                groups_pb2.Group(
                    name="auth.profiles.grp_managers",
                    permissions={
                        "auth.profiles": 1,
                        "auth.profiles.attrs": 15,
                        "auth.profiles.tags": 15,
                    },
                ),
                groups_pb2.Group(
                    name="auth.sessions.grp_consumers",
                    permissions={"auth.sessions.attrs": 2, "auth.sessions.presets": 2},
                ),
                groups_pb2.Group(
                    name="auth.sessions.grp_managers",
                    permissions={
                        "auth.sessions.attrs": 15,
                        "auth.sessions.presets": 15,
                    },
                ),
                groups_pb2.Group(
                    name="auth.sessions.grp_admins",
                    permissions={
                        "auth.sessions": 28,
                        "auth.sessions.attrs": 15,
                        "auth.sessions.presets": 63,
                        "auth.sessions.slices": 1,
                    },
                ),
                groups_pb2.Group(
                    name="auth.activities.grp_auditors",
                    permissions={"auth.activities": 1, "auth.activities.slices": 1},
                ),
                groups_pb2.Group(
                    name="app.grp_admins", permissions={"auth.access.members": 7}
                ),
                groups_pb2.Group(
                    name="app.grp_archivists",
                    permissions={
                        "auth.activities.slices": 2,
                        "auth.sessions.slices": 2,
                    },
                ),
            ],
        )

    async def test_the_members_are_managed(self) -> None:
        members = (await self.connect()).auth_access_members
        await self.project.auth.storage.profiles.create(
            AuthProfile(uid="a1", created_at=NOW)
        )
        membership = members_pb2.Membership(group="app.grp_admins", profile_uid="a1")
        await members.AddMember(members_pb2.AddMemberRequest(membership=membership))
        reply = await members.ListMembers(
            members_pb2.ListMembersRequest(group="app.grp_admins")
        )
        self.assertEqual(list(reply.profile_uids), ["a1"])
        groups = await members.ListMemberGroups(
            members_pb2.ListMemberGroupsRequest(profile_uid="a1")
        )
        self.assertEqual(list(groups.groups), ["app.grp_admins"])
        await members.RemoveMember(
            members_pb2.RemoveMemberRequest(membership=membership)
        )
        reply = await members.ListMembers(
            members_pb2.ListMembersRequest(group="app.grp_admins")
        )
        self.assertEqual(list(reply.profile_uids), [])

    async def test_the_errors_of_the_members_have_their_statuses(self) -> None:
        members = (await self.connect()).auth_access_members
        for membership, reason, metadata in (
            (
                members_pb2.Membership(group="guests", profile_uid="a1"),
                "GROUP_NOT_FOUND",
                {"group": "guests"},
            ),
            (
                members_pb2.Membership(group="app.grp_admins", profile_uid="a1"),
                "PROFILE_NOT_FOUND",
                {"uid": "a1"},
            ),
        ):
            with self.assertRaises(GrpcError) as error:
                await members.AddMember(
                    members_pb2.AddMemberRequest(membership=membership)
                )
            self.assertEqual(
                (
                    error.exception.code,
                    error.exception.domain,
                    error.exception.reason,
                    error.exception.metadata,
                ),
                (grpc.StatusCode.NOT_FOUND, "ingot-auth", reason, metadata),
            )

    async def test_the_administration_refuses_who_it_cannot_tell(self) -> None:
        client = await self.connect(TstAnonymousProject)
        for call in (
            client.auth_profiles_tags.ListTags(profile_tags_pb2.ListTagsRequest()),
            client.auth_profiles_tags.CreateTag(
                profile_tags_pb2.CreateTagRequest(
                    tag=profile_tags_pb2.Tag(uid=1, name="beta")
                )
            ),
            client.auth_profiles_attrs.ListAttrs(profile_attrs_pb2.ListAttrsRequest()),
            client.auth_sessions_attrs.ListAttrs(session_attrs_pb2.ListAttrsRequest()),
            client.auth_sessions_presets.ListBindings(
                presets_pb2.ListBindingsRequest()
            ),
            client.auth_access_groups.ListGroups(groups_pb2.ListGroupsRequest()),
            client.auth_access_members.ListMembers(
                members_pb2.ListMembersRequest(group="app.grp_admins")
            ),
        ):
            with self.assertRaises(GrpcError) as error:
                await call
            self.assertEqual(error.exception.code, grpc.StatusCode.PERMISSION_DENIED)
            self.assertEqual(error.exception.reason, "PERMISSION_DENIED")
