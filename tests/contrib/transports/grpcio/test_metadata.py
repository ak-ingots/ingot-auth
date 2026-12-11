"""The metadata over gRPC."""

import grpc
from ingot_grpcio.grpc.errors import GrpcError
from ingot_grpcio.grpc.services.export import build_descriptor_set

from ingot_auth.access.groups import (
    AuthGroupsUnit,
)
from ingot_auth.access.members import (
    AuthMembersUnit,
)
from ingot_auth.activities import (
    AuthActivitiesUnit,
)
from ingot_auth.api.access.groups.v1 import (
    groups_pb2,
)
from ingot_auth.api.access.members.v1 import (
    members_pb2,
)
from ingot_auth.api.activities.v1 import activities_pb2
from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.api.metadata.v1 import metadata_pb2
from ingot_auth.api.methods.email_code.v1 import email_code_pb2
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.api.profiles.attrs.v1 import attrs_pb2 as profile_attrs_pb2
from ingot_auth.api.profiles.v1 import profiles_pb2
from ingot_auth.api.sessions.v1 import sessions_pb2
from ingot_auth.api.sign_in.v1 import sign_in_pb2
from ingot_auth.api.sign_up.v1 import sign_up_pb2
from ingot_auth.contrib.transports.grpcio import (
    AuthGrpcMetadataBinding,
)
from ingot_auth.metadata import (
    AuthMetadataUnit,
)
from ingot_auth.methods.email_code import (
    AuthEmailCodeMethod,
)
from ingot_auth.methods.nickname import (
    AuthNicknameMethod,
)
from ingot_auth.profiles import (
    AuthProfilesUnit,
)
from ingot_auth.profiles.attrs import BaseAuthProfileAttrUnit
from ingot_auth.sessions import (
    AuthSessionsUnit,
)
from ingot_auth.sign_in import (
    AuthSignInUnit,
)
from ingot_auth.sign_up import (
    AuthSignUpUnit,
)

from .fixtures import (
    GrpcTestCase,
    TstAnonymousProject,
    TstClosedProject,
    TstMethodsProject,
)


def get_context_attrs(flow: str) -> list[attrs_pb2.AttrInfo]:
    """What every flow takes of the client: the IP is of the transport."""
    return [
        attrs_pb2.AttrInfo(
            name=f"auth.{flow}.context.{name}",
            kind=attrs_pb2.ATTR_KIND_STR,
            purpose=purpose,
        )
        for name, purpose in (
            ("device", attrs_pb2.ATTR_PURPOSE_NECESSARY),
            ("locale", attrs_pb2.ATTR_PURPOSE_FUNCTIONAL),
        )
    ]


class MetadataTestCase(GrpcTestCase):
    async def test_the_metadata_is_public_by_default(self) -> None:
        client = await self.connect(TstAnonymousProject)
        reply = await client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest()
        )
        self.assertEqual(
            reply,
            metadata_pb2.GetMetadataResponse(
                step_up=metadata_pb2.StepUp(
                    kinds=[metadata_pb2.StepUp.Kind(name="password")]
                ),
                contexts=[
                    metadata_pb2.Context(
                        name=f"auth.{flow}.context", attrs=get_context_attrs(flow)
                    )
                    for flow in ("sign_up", "sign_in")
                ],
            ),
        )

    async def test_an_application_may_close_the_metadata(self) -> None:
        client = await self.connect(TstClosedProject)
        with self.assertRaises(GrpcError) as error:
            await client.auth_metadata.GetMetadata(metadata_pb2.GetMetadataRequest())
        self.assertEqual(error.exception.code, grpc.StatusCode.PERMISSION_DENIED)

    async def test_the_metadata_gives_the_methods_with_their_flows(self) -> None:
        client = await self.connect(TstMethodsProject)
        reply = await client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest()
        )
        self.assertEqual(
            list(reply.methods),
            [
                metadata_pb2.Method(name="nickname", sign_up=False, sign_in=True),
                metadata_pb2.Method(name="no_flow", sign_up=False, sign_in=False),
            ],
        )

    async def test_the_permissions_of_the_contract_are_those_of_the_auth(self) -> None:
        for flags, permission in (
            (AuthMetadataUnit.Flags, metadata_pb2.Permission),
            (AuthGroupsUnit.Flags, groups_pb2.Permission),
            (AuthMembersUnit.Flags, members_pb2.Permission),
            (AuthNicknameMethod.Flags, nickname_pb2.Permission),
            (AuthEmailCodeMethod.Flags, email_code_pb2.Permission),
            (AuthSignUpUnit.Flags, sign_up_pb2.Permission),
            (AuthSignInUnit.Flags, sign_in_pb2.Permission),
            (AuthSessionsUnit.Flags, sessions_pb2.Permission),
            (AuthProfilesUnit.Flags, profiles_pb2.Permission),
            (BaseAuthProfileAttrUnit.Flags, profile_attrs_pb2.Permission),
            (AuthActivitiesUnit.Flags, activities_pb2.Permission),
        ):
            expected = {
                f"PERMISSION_{name}": item.value
                for name, item in flags.__members__.items()
            }
            values = dict(permission.items())
            del values["PERMISSION_UNSPECIFIED"]
            self.assertEqual(values, expected)

    async def test_a_public_export_holds_the_metadata_alone(self) -> None:
        exported = build_descriptor_set([AuthGrpcMetadataBinding.auth_metadata])
        names = [file.name for file in exported.file]
        # of the auth the metadata and the attributes it lists, no service
        # more, beside the annotations of HTTP it needs
        self.assertEqual(
            sorted(name for name in names if name.startswith("ingot_auth/")),
            [
                "ingot_auth/api/attrs/v1/attrs.proto",
                "ingot_auth/api/metadata/v1/metadata.proto",
            ],
        )
        self.assertIn("google/api/annotations.proto", names)
