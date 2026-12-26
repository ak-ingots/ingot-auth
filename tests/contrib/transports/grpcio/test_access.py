"""The groups and the members over gRPC."""

import grpc

from ingot_auth.api.access.groups.v1 import groups_pb2
from ingot_auth.api.access.members.v1 import members_pb2

from .fixtures import GrpcTestCase

ADMINS = "app.grp_admins"


class AccessTestCase(GrpcTestCase):
    async def test_the_groups_are_listed_with_their_grants(self) -> None:
        groups = (await self.connect()).auth_access_groups
        admin = await self.add_user("eve", ADMINS)
        reply = await groups.ListGroups(
            groups_pb2.ListGroupsRequest(), metadata=admin.bearer
        )
        grants = {group.name: dict(group.permissions) for group in reply.groups}
        self.assertEqual(
            set(grants),
            {
                "auth.grp_signed_in",
                "auth.grp_system",
                "auth.sessions.grp_admins",
                "auth.activities.grp_auditors",
                ADMINS,
            },
        )
        self.assertEqual(
            grants["auth.sessions.grp_admins"],
            {"auth.sessions": 28, "auth.sessions.slices": 1},
        )

    async def test_the_members_are_added_listed_and_removed(self) -> None:
        members = (await self.connect()).auth_access_members
        admin = await self.add_user("eve", ADMINS)
        uid = await self.sign_up("alice")
        membership = members_pb2.Membership(group=ADMINS, profile_uid=uid)

        async def read() -> tuple[set[str], list[str]]:
            uids = await members.ListMembers(
                members_pb2.ListMembersRequest(group=ADMINS), metadata=admin.bearer
            )
            groups = await members.ListMemberGroups(
                members_pb2.ListMemberGroupsRequest(profile_uid=uid),
                metadata=admin.bearer,
            )
            return set(uids.profile_uids), list(groups.groups)

        await members.AddMember(
            members_pb2.AddMemberRequest(membership=membership), metadata=admin.bearer
        )
        self.assertEqual(await read(), ({admin.uid, uid}, [ADMINS]))
        await members.RemoveMember(
            members_pb2.RemoveMemberRequest(membership=membership),
            metadata=admin.bearer,
        )
        self.assertEqual(await read(), ({admin.uid}, []))
        for group, profile_uid, reason, metadata in (
            ("guests", uid, "GROUP_NOT_FOUND", {"group": "guests"}),
            (ADMINS, "nobody", "PROFILE_NOT_FOUND", {"uid": "nobody"}),
        ):
            with self.subTest(reason):
                wrong = members_pb2.Membership(group=group, profile_uid=profile_uid)
                await self.assert_refused(
                    members.AddMember(
                        members_pb2.AddMemberRequest(membership=wrong),
                        metadata=admin.bearer,
                    ),
                    grpc.StatusCode.NOT_FOUND,
                    reason,
                    metadata,
                )

    async def test_the_administration_refuses_who_is_no_admin(self) -> None:
        client = await self.connect()
        alice = await self.add_user("alice")
        membership = members_pb2.Membership(group=ADMINS, profile_uid=alice.uid)
        groups, members = client.auth_access_groups, client.auth_access_members
        for metadata in ([], alice.bearer):
            for name, call in (
                (
                    "ListGroups",
                    groups.ListGroups(
                        groups_pb2.ListGroupsRequest(), metadata=metadata
                    ),
                ),
                (
                    "ListMembers",
                    members.ListMembers(
                        members_pb2.ListMembersRequest(group=ADMINS), metadata=metadata
                    ),
                ),
                (
                    "AddMember",
                    members.AddMember(
                        members_pb2.AddMemberRequest(membership=membership),
                        metadata=metadata,
                    ),
                ),
            ):
                with self.subTest(name, metadata=metadata):
                    await self.assert_refused(
                        call, grpc.StatusCode.PERMISSION_DENIED, "PERMISSION_DENIED"
                    )
