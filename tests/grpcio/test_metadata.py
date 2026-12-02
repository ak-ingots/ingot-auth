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
from ingot_auth.contrib.transports.grpcio import (
    AuthGrpcMetadataBinding,
)
from ingot_auth.api.access.groups.v1 import (
    groups_pb2,
)
from ingot_auth.api.access.members.v1 import (
    members_pb2,
)
from ingot_auth.api.metadata.v1 import metadata_pb2
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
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
from ingot_auth.api.sign_in.v1 import sign_in_pb2
from ingot_auth.api.sessions.v1 import sessions_pb2
from ingot_auth.activities import (
    AuthActivitiesUnit,
)
from ingot_auth.api.activities.v1 import activities_pb2
from ingot_auth.api.profiles.v1 import profiles_pb2
from ingot_auth.profiles import (
    AuthProfilesUnit,
)
from ingot_auth.api.sign_up.v1 import sign_up_pb2
from ingot_auth.methods.email_code import (
    AuthEmailCodeMethod,
)
from ingot_auth.api.methods.email_code.v1 import email_code_pb2
from ingot_auth.metadata import (
    AuthMetadataUnit,
)
from ingot_auth.methods.nickname import (
    AuthNicknameMethod,
)
from ingot_auth.profiles.attrs import (
    AuthAttrsUnit,
)
from ingot_auth.profiles.tags import (
    AuthTagsUnit,
)
from ingot_auth.sessions.attrs import (
    AuthSessionAttrsUnit,
)
from ingot_auth.sessions.presets import (
    AuthSessionPresetsUnit,
)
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


class MetadataTestCase(GrpcTestCase):
    async def test_the_metadata_is_public_by_default(self) -> None:
        client = await self.connect(TstAnonymousProject)
        reply = await client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest()
        )
        self.assertEqual(
            reply,
            metadata_pb2.GetMetadataResponse(
                profile=metadata_pb2.Profile(),
                session=metadata_pb2.Session(),
                step_up=metadata_pb2.StepUp(
                    kinds=[metadata_pb2.StepUp.Kind(name="password")]
                ),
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

    async def test_the_metadata_gives_the_registries(self) -> None:
        client = await self.connect()
        await client.auth_profiles_tags.CreateTag(
            profile_tags_pb2.CreateTagRequest(
                tag=profile_tags_pb2.Tag(uid=1, name="beta")
            )
        )
        await client.auth_profiles_attrs.CreateAttr(
            profile_attrs_pb2.CreateAttrRequest(
                attr=profile_attrs_pb2.Attr(
                    uid=7, name="title/en", type=profile_attrs_pb2.ATTR_TYPE_STR
                )
            )
        )
        for attr_uid, name, source in (
            (1, "device", session_attrs_pb2.ATTR_SOURCE_CLIENT),
            (2, "ip", session_attrs_pb2.ATTR_SOURCE_TRANSPORT),
        ):
            await client.auth_sessions_attrs.CreateAttr(
                session_attrs_pb2.CreateAttrRequest(
                    attr=session_attrs_pb2.Attr(
                        uid=attr_uid,
                        name=name,
                        type=session_attrs_pb2.ATTR_TYPE_STR,
                        source=source,
                    )
                )
            )
        presets = client.auth_sessions_presets
        await presets.CreatePreset(
            presets_pb2.CreatePresetRequest(
                preset=presets_pb2.Preset(uid=1, name="sign_in")
            )
        )
        for attr_uid in (1, 2):
            await presets.BindAttr(
                presets_pb2.BindAttrRequest(
                    binding=presets_pb2.Binding(
                        preset_uid=1, attr_uid=attr_uid, required=True
                    )
                )
            )
        reply = await client.auth_metadata.GetMetadata(
            metadata_pb2.GetMetadataRequest()
        )
        self.assertEqual(
            reply.profile,
            metadata_pb2.Profile(
                tags=[metadata_pb2.Profile.Tag(uid=1, name="beta")],
                attrs=[
                    metadata_pb2.Profile.Attr(
                        uid=7, name="title/en", type=metadata_pb2.ATTR_TYPE_STR
                    )
                ],
            ),
        )
        # the transport gives the IP: neither it nor its binding is the client's
        self.assertEqual(
            reply.session,
            metadata_pb2.Session(
                attrs=[
                    metadata_pb2.Session.Attr(
                        uid=1, name="device", type=metadata_pb2.ATTR_TYPE_STR
                    )
                ],
                presets=[metadata_pb2.Session.Preset(uid=1, name="sign_in")],
                bindings=[
                    metadata_pb2.Session.Binding(
                        preset_uid=1, attr_uid=1, required=True
                    )
                ],
            ),
        )

    async def test_the_permissions_of_the_contract_are_those_of_the_auth(self) -> None:
        for flags, permission in (
            (AuthTagsUnit.Flags, profile_tags_pb2.Permission),
            (AuthAttrsUnit.Flags, profile_attrs_pb2.Permission),
            (AuthSessionAttrsUnit.Flags, session_attrs_pb2.Permission),
            (AuthSessionPresetsUnit.Flags, presets_pb2.Permission),
            (AuthMetadataUnit.Flags, metadata_pb2.Permission),
            (AuthGroupsUnit.Flags, groups_pb2.Permission),
            (AuthMembersUnit.Flags, members_pb2.Permission),
            (AuthNicknameMethod.Flags, nickname_pb2.Permission),
            (AuthEmailCodeMethod.Flags, email_code_pb2.Permission),
            (AuthSignUpUnit.Flags, sign_up_pb2.Permission),
            (AuthSignInUnit.Flags, sign_in_pb2.Permission),
            (AuthSessionsUnit.Flags, sessions_pb2.Permission),
            (AuthProfilesUnit.Flags, profiles_pb2.Permission),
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
        # of the auth the metadata alone, beside the annotations of HTTP it needs
        self.assertEqual(
            [name for name in names if name.startswith("ingot_auth/")],
            ["ingot_auth/api/metadata/v1/metadata.proto"],
        )
        self.assertIn("google/api/annotations.proto", names)
