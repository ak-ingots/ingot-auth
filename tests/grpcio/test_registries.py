"""The registries over gRPC: their services, their messages, their errors."""

import grpc
from ingot_grpcio.grpc.errors import GrpcError

from ingot_auth.api.metadata.v1 import metadata_pb2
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
    AuthAttrType,
    AuthSessionAttrSource,
)


from .fixtures import GrpcTestCase


class RegistriesTestCase(GrpcTestCase):
    async def test_the_tags_are_managed(self) -> None:
        tags = (await self.connect()).auth_profiles_tags
        beta = profile_tags_pb2.Tag(uid=1, name="beta")
        self.assertEqual(
            (await tags.CreateTag(profile_tags_pb2.CreateTagRequest(tag=beta))).tag,
            beta,
        )
        preview = profile_tags_pb2.Tag(uid=1, name="preview")
        self.assertEqual(
            (
                await tags.RenameTag(
                    profile_tags_pb2.RenameTagRequest(uid=1, name="preview")
                )
            ).tag,
            preview,
        )
        reply = await tags.ListTags(profile_tags_pb2.ListTagsRequest())
        self.assertEqual(list(reply.tags), [preview])
        await tags.DeleteTag(profile_tags_pb2.DeleteTagRequest(uid=1))
        self.assertEqual(
            len((await tags.ListTags(profile_tags_pb2.ListTagsRequest())).tags), 0
        )

    async def test_the_attrs_are_managed(self) -> None:
        attrs = (await self.connect()).auth_profiles_attrs
        attr = profile_attrs_pb2.Attr(
            uid=1, name="phone", type=profile_attrs_pb2.ATTR_TYPE_STR
        )
        self.assertEqual(
            (
                await attrs.CreateAttr(profile_attrs_pb2.CreateAttrRequest(attr=attr))
            ).attr,
            attr,
        )
        renamed = profile_attrs_pb2.Attr(
            uid=1, name="mobile", type=profile_attrs_pb2.ATTR_TYPE_STR
        )
        self.assertEqual(
            (
                await attrs.RenameAttr(
                    profile_attrs_pb2.RenameAttrRequest(uid=1, name="mobile")
                )
            ).attr,
            renamed,
        )
        reply = await attrs.ListAttrs(profile_attrs_pb2.ListAttrsRequest())
        self.assertEqual(list(reply.attrs), [renamed])
        await attrs.DeleteAttr(profile_attrs_pb2.DeleteAttrRequest(uid=1))
        self.assertEqual(
            len((await attrs.ListAttrs(profile_attrs_pb2.ListAttrsRequest())).attrs), 0
        )

    async def test_the_session_attrs_are_managed(self) -> None:
        session_attrs = (await self.connect()).auth_sessions_attrs
        ip = session_attrs_pb2.Attr(
            uid=1,
            name="ip",
            type=session_attrs_pb2.ATTR_TYPE_STR,
            source=session_attrs_pb2.ATTR_SOURCE_TRANSPORT,
        )
        created = await session_attrs.CreateAttr(
            session_attrs_pb2.CreateAttrRequest(attr=ip)
        )
        self.assertEqual(created.attr, ip)
        renamed = session_attrs_pb2.Attr()
        renamed.CopyFrom(ip)
        renamed.name = "peer/ip"
        reply = await session_attrs.RenameAttr(
            session_attrs_pb2.RenameAttrRequest(uid=1, name="peer/ip")
        )
        self.assertEqual(reply.attr, renamed)
        listed = await session_attrs.ListAttrs(session_attrs_pb2.ListAttrsRequest())
        self.assertEqual(list(listed.attrs), [renamed])
        await session_attrs.DeleteAttr(session_attrs_pb2.DeleteAttrRequest(uid=1))
        listed = await session_attrs.ListAttrs(session_attrs_pb2.ListAttrsRequest())
        self.assertEqual(len(listed.attrs), 0)

    async def test_the_session_presets_are_managed(self) -> None:
        client = await self.connect()
        await client.auth_sessions_attrs.CreateAttr(
            session_attrs_pb2.CreateAttrRequest(
                attr=session_attrs_pb2.Attr(
                    uid=1,
                    name="device",
                    type=session_attrs_pb2.ATTR_TYPE_STR,
                    source=session_attrs_pb2.ATTR_SOURCE_CLIENT,
                )
            )
        )
        presets = client.auth_sessions_presets
        preset = presets_pb2.Preset(uid=1, name="sign_in")
        created = await presets.CreatePreset(
            presets_pb2.CreatePresetRequest(preset=preset)
        )
        self.assertEqual(created.preset, preset)
        renamed = await presets.RenamePreset(
            presets_pb2.RenamePresetRequest(uid=1, name="sign_up")
        )
        self.assertEqual(renamed.preset, presets_pb2.Preset(uid=1, name="sign_up"))
        listed = await presets.ListPresets(presets_pb2.ListPresetsRequest())
        self.assertEqual(list(listed.presets), [renamed.preset])
        binding = presets_pb2.Binding(preset_uid=1, attr_uid=1, required=True)
        bound = await presets.BindAttr(presets_pb2.BindAttrRequest(binding=binding))
        self.assertEqual(bound.binding, binding)
        bindings = await presets.ListBindings(presets_pb2.ListBindingsRequest())
        self.assertEqual(list(bindings.bindings), [binding])
        await presets.UnbindAttr(
            presets_pb2.UnbindAttrRequest(preset_uid=1, attr_uid=1)
        )
        bindings = await presets.ListBindings(presets_pb2.ListBindingsRequest())
        self.assertEqual(len(bindings.bindings), 0)
        await presets.DeletePreset(presets_pb2.DeletePresetRequest(uid=1))
        listed = await presets.ListPresets(presets_pb2.ListPresetsRequest())
        self.assertEqual(len(listed.presets), 0)

    async def test_an_attr_not_bound_is_not_found(self) -> None:
        presets = (await self.connect()).auth_sessions_presets
        await presets.CreatePreset(
            presets_pb2.CreatePresetRequest(preset=presets_pb2.Preset(uid=1, name="a"))
        )
        with self.assertRaises(GrpcError) as error:
            await presets.UnbindAttr(
                presets_pb2.UnbindAttrRequest(preset_uid=1, attr_uid=2)
            )
        self.assertEqual(
            (error.exception.code, error.exception.metadata),
            (
                grpc.StatusCode.NOT_FOUND,
                {"registry": "sessions.presets", "key": "1:2"},
            ),
        )

    async def test_every_source_of_the_session_attrs_has_a_message(self) -> None:
        expected = {f"ATTR_SOURCE_{item.name}" for item in AuthSessionAttrSource}
        names = set(session_attrs_pb2.AttrSource.keys())
        self.assertEqual(expected, names - {"ATTR_SOURCE_UNSPECIFIED"})

    async def test_a_session_attr_needs_a_type_and_a_source(self) -> None:
        session_attrs = (await self.connect()).auth_sessions_attrs
        for attr_type, source, key in (
            (
                session_attrs_pb2.ATTR_TYPE_UNSPECIFIED,
                session_attrs_pb2.ATTR_SOURCE_CLIENT,
                "0",
            ),
            (
                session_attrs_pb2.ATTR_TYPE_STR,
                session_attrs_pb2.ATTR_SOURCE_UNSPECIFIED,
                "0",
            ),
        ):
            session_attr = session_attrs_pb2.Attr(
                uid=1, name="device", type=attr_type, source=source
            )
            with self.assertRaises(GrpcError) as error:
                await session_attrs.CreateAttr(
                    session_attrs_pb2.CreateAttrRequest(attr=session_attr)
                )
            self.assertEqual(
                (
                    error.exception.code,
                    error.exception.reason,
                    error.exception.metadata,
                ),
                (
                    grpc.StatusCode.INVALID_ARGUMENT,
                    "ITEM_INVALID",
                    {"registry": "sessions.attrs", "key": key},
                ),
            )

    async def test_every_type_of_the_attrs_has_a_message(self) -> None:
        expected = {f"ATTR_TYPE_{item.name}" for item in AuthAttrType}
        for attr_type in (
            metadata_pb2.AttrType,
            profile_attrs_pb2.AttrType,
            session_attrs_pb2.AttrType,
        ):
            names = set(attr_type.keys()) - {"ATTR_TYPE_UNSPECIFIED"}
            self.assertEqual(expected, names)

    async def test_an_attr_needs_a_type(self) -> None:
        attrs = (await self.connect()).auth_profiles_attrs
        with self.assertRaises(GrpcError) as error:
            await attrs.CreateAttr(
                profile_attrs_pb2.CreateAttrRequest(
                    attr=profile_attrs_pb2.Attr(
                        uid=1,
                        name="phone",
                        type=profile_attrs_pb2.ATTR_TYPE_UNSPECIFIED,
                    )
                )
            )
        self.assertEqual(error.exception.code, grpc.StatusCode.INVALID_ARGUMENT)
        self.assertEqual(error.exception.reason, "ITEM_INVALID")

    async def test_the_errors_of_the_registries_have_their_statuses(self) -> None:
        tags = (await self.connect()).auth_profiles_tags
        await tags.CreateTag(
            profile_tags_pb2.CreateTagRequest(
                tag=profile_tags_pb2.Tag(uid=1, name="beta")
            )
        )
        for call, code, reason, key in (
            (
                tags.CreateTag(
                    profile_tags_pb2.CreateTagRequest(
                        tag=profile_tags_pb2.Tag(uid=1, name="staff")
                    )
                ),
                grpc.StatusCode.ALREADY_EXISTS,
                "ITEM_CONFLICT",
                "1",
            ),
            (
                tags.CreateTag(
                    profile_tags_pb2.CreateTagRequest(
                        tag=profile_tags_pb2.Tag(uid=2, name="Staff")
                    )
                ),
                grpc.StatusCode.INVALID_ARGUMENT,
                "ITEM_INVALID",
                "Staff",
            ),
            (
                tags.DeleteTag(profile_tags_pb2.DeleteTagRequest(uid=3)),
                grpc.StatusCode.NOT_FOUND,
                "ITEM_NOT_FOUND",
                "3",
            ),
        ):
            with self.assertRaises(GrpcError) as error:
                await call
            self.assertEqual(
                (
                    error.exception.code,
                    error.exception.domain,
                    error.exception.reason,
                    error.exception.metadata,
                ),
                (code, "ingot-auth", reason, {"registry": "profiles.tags", "key": key}),
            )
