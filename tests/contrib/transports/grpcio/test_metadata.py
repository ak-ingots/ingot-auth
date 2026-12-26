"""The metadata over gRPC, and what of the contract repeats the auth."""

import typing as t

import grpc
from ingot_grpcio.grpc.services.export import build_descriptor_set
from ingots.defaults.operations import Permissions
from ingots.puer import Slot

from ingot_auth.access.groups import AuthGroupsUnit, AuthSystemGroup
from ingot_auth.access.members import AuthMembersUnit
from ingot_auth.activities import AuthActivitiesUnit
from ingot_auth.api.access.groups.v1 import groups_pb2
from ingot_auth.api.access.members.v1 import members_pb2
from ingot_auth.api.activities.slices.v1 import slices_pb2 as activities_slices_pb2
from ingot_auth.api.activities.v1 import activities_pb2
from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.api.attrs.values import KINDS, PURPOSES
from ingot_auth.api.metadata.rpcs import build_step_up_message
from ingot_auth.api.metadata.v1 import metadata_pb2
from ingot_auth.api.methods.email_code.v1 import email_code_pb2
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.api.methods.password.v1 import password_pb2
from ingot_auth.api.profiles.attrs.v1 import attrs_pb2 as profile_attrs_pb2
from ingot_auth.api.profiles.v1 import profiles_pb2
from ingot_auth.api.sessions.slices.v1 import slices_pb2 as sessions_slices_pb2
from ingot_auth.api.sessions.v1 import sessions_pb2
from ingot_auth.api.sign_in.v1 import sign_in_pb2
from ingot_auth.api.sign_up.v1 import sign_up_pb2
from ingot_auth.api.step_up.pin.v1 import pin_pb2
from ingot_auth.attrs import ATTR_KINDS, AuthAttrPurpose
from ingot_auth.contrib.transports.grpcio import AuthGrpcMetadataBinding
from ingot_auth.metadata import AuthMetadataUnit, AuthStepUpMetadata
from ingot_auth.methods.email_code import AuthEmailCodeMethod
from ingot_auth.methods.nickname import AuthNicknameMethod
from ingot_auth.methods.password import AuthPassword
from ingot_auth.policies import AuthLengthConfig
from ingot_auth.profiles import AuthProfilesUnit
from ingot_auth.profiles.attrs import BaseAuthProfileAttrUnit
from ingot_auth.sessions import AuthSessionsUnit
from ingot_auth.sign_in import AuthSignInUnit
from ingot_auth.sign_up import AuthSignUpUnit
from ingot_auth.slices import BaseAuthSlicesUnit
from ingot_auth.step_up.pin import AuthPinProof, AuthPinUnit

from .fixtures import GrpcTestCase, TstAuthUnit, TstProject
from tests import masks


class ClosedSystemGroup(AuthSystemGroup):
    """The metadata closed to anyone."""

    @t.override
    def _get_permissions(self) -> Permissions:
        return super()._get_permissions() - masks(AuthMetadataUnit.Flags.CAN_READ)


class ClosedAuthUnit(TstAuthUnit):
    grp_system = Slot(ClosedSystemGroup)


class ClosedProject(TstProject):
    auth = Slot(ClosedAuthUnit)


class MetadataTestCase(GrpcTestCase):
    async def test_anyone_reads_the_metadata_before_a_sign_in(self) -> None:
        client = await self.connect(AUTH_SIGN_UP_NICKNAME_ENABLED="off")
        attr = attrs_pb2.AttrInfo
        text = attrs_pb2.ATTR_KIND_STR
        expected = metadata_pb2.GetMetadataResponse(
            methods=[
                metadata_pb2.Method(name="nickname", sign_up=False, sign_in=True),
                metadata_pb2.Method(name="email_code", sign_up=True, sign_in=True),
            ],
            step_up=metadata_pb2.StepUp(
                kinds=[
                    metadata_pb2.StepUp.Kind(name="password"),
                    metadata_pb2.StepUp.Kind(
                        name="pin",
                        pin=metadata_pb2.StepUp.PinPolicy(min_length=4, max_length=8),
                    ),
                ]
            ),
            profile_attrs=[
                attr(
                    name="auth.profiles.display_name",
                    kind=text,
                    purpose=attrs_pb2.ATTR_PURPOSE_FUNCTIONAL,
                )
            ],
            # what a flow takes of the client: the IP is of the transport
            contexts=[
                metadata_pb2.Context(
                    name=f"auth.{flow}.context",
                    attrs=[
                        attr(
                            name=f"auth.{flow}.context.device",
                            kind=text,
                            purpose=attrs_pb2.ATTR_PURPOSE_NECESSARY,
                        ),
                        attr(
                            name=f"auth.{flow}.context.locale",
                            kind=text,
                            purpose=attrs_pb2.ATTR_PURPOSE_FUNCTIONAL,
                        ),
                    ],
                )
                for flow in ("sign_up", "sign_in")
            ],
        )
        for metadata in ([], [("authorization", "Bearer unknown")]):
            with self.subTest(metadata=metadata):
                reply = await client.auth_metadata.GetMetadata(
                    metadata_pb2.GetMetadataRequest(), metadata=metadata
                )
                self.assertEqual(reply, expected)

    async def test_an_application_may_close_the_metadata(self) -> None:
        client = await self.connect(ClosedProject)
        await self.assert_refused(
            client.auth_metadata.GetMetadata(metadata_pb2.GetMetadataRequest()),
            grpc.StatusCode.PERMISSION_DENIED,
            "PERMISSION_DENIED",
        )

    def test_a_pin_of_no_longest_length_is_told_with_none(self) -> None:
        message = build_step_up_message(
            AuthStepUpMetadata(
                kinds=(AuthPinProof,), pin_lengths=AuthLengthConfig(min=6)
            )
        )
        self.assertEqual(
            list(message.kinds),
            [
                metadata_pb2.StepUp.Kind(
                    name="pin", pin=metadata_pb2.StepUp.PinPolicy(min_length=6)
                )
            ],
        )

    def test_the_contract_repeats_the_flags_the_kinds_and_the_purposes(self) -> None:
        for flags, permission in (
            (AuthMetadataUnit.Flags, metadata_pb2.Permission),
            (AuthGroupsUnit.Flags, groups_pb2.Permission),
            (AuthMembersUnit.Flags, members_pb2.Permission),
            (AuthNicknameMethod.Flags, nickname_pb2.Permission),
            (AuthEmailCodeMethod.Flags, email_code_pb2.Permission),
            (AuthPassword.Flags, password_pb2.Permission),
            (AuthPinUnit.Flags, pin_pb2.Permission),
            (AuthSignUpUnit.Flags, sign_up_pb2.Permission),
            (AuthSignInUnit.Flags, sign_in_pb2.Permission),
            (AuthSessionsUnit.Flags, sessions_pb2.Permission),
            (BaseAuthSlicesUnit.Flags, sessions_slices_pb2.Permission),
            (BaseAuthSlicesUnit.Flags, activities_slices_pb2.Permission),
            (AuthProfilesUnit.Flags, profiles_pb2.Permission),
            (BaseAuthProfileAttrUnit.Flags, profile_attrs_pb2.Permission),
            (AuthActivitiesUnit.Flags, activities_pb2.Permission),
        ):
            with self.subTest(flags.__qualname__):
                expected = {f"PERMISSION_{flag.name}": flag.value for flag in flags}
                self.assertEqual(
                    dict(permission.items()), {"PERMISSION_UNSPECIFIED": 0, **expected}
                )
        self.assertEqual(
            {name: attrs_pb2.AttrKind.Name(kind) for name, kind in KINDS.items()},
            {name: f"ATTR_KIND_{name.upper()}" for name in ATTR_KINDS.values()},
        )
        self.assertEqual(
            {
                purpose: attrs_pb2.AttrPurpose.Name(told)
                for purpose, told in PURPOSES.items()
            },
            {purpose: f"ATTR_PURPOSE_{purpose.name}" for purpose in AuthAttrPurpose},
        )

    def test_a_public_export_holds_the_metadata_alone(self) -> None:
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
