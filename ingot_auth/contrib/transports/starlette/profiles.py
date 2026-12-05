"""The profile of the caller over HTTP, and the values of its attributes."""

__all__ = ("AuthStarletteOwnProfileAttrsEndpoint", "AuthStarletteOwnProfileEndpoint")

import typing as t

from ingot_starlette.contrib.protobuf import StarletteProtobufRpc
from starlette.requests import Request

from ingot_auth.api import AuthProfileAttrsRpc, AuthProfilesRpc
from ingot_auth.api.profiles.attrs.v1 import attrs_pb2
from ingot_auth.api.profiles.v1 import profiles_pb2

from .base import BaseAuthStarletteEndpoint

if t.TYPE_CHECKING:
    from collections.abc import Iterator

    from ingot_auth.project import AuthProject

SERVICE: t.Final = profiles_pb2.DESCRIPTOR.services_by_name["Profiles"]
ATTRS_SERVICE: t.Final = attrs_pb2.DESCRIPTOR.services_by_name["Attrs"]


class AuthStarletteOwnProfileEndpoint(AuthProfilesRpc, BaseAuthStarletteEndpoint):
    """
    The profile of the caller of the token, of
    :class:`~ingot_auth.api.AuthProfilesRpc`, its
    values, its permissions and its hash: ``GET /v1/ownProfile``.
    """

    project: "AuthProject"

    async def get_own_profile(
        self, message: profiles_pb2.GetOwnProfileRequest, request: Request
    ) -> profiles_pb2.GetOwnProfileResponse:
        return await self.rpc_get_own_profile(message, self.get_rpc_context(request))

    @t.override
    def _iter_rpcs(self) -> "Iterator[StarletteProtobufRpc]":
        methods = SERVICE.methods_by_name
        yield StarletteProtobufRpc(
            method=methods["GetOwnProfile"], handler=self.get_own_profile
        )


class AuthStarletteOwnProfileAttrsEndpoint(
    AuthProfileAttrsRpc, BaseAuthStarletteEndpoint
):
    """
    The values of the attributes of the profile of the caller of the token,
    of :class:`~ingot_auth.api.AuthProfileAttrsRpc`, its own set: ``POST
    /v1/ownProfile/attrs:set``. Those of any profile, for the support, are
    served over gRPC alone.
    """

    project: "AuthProject"

    async def set_own_attr(
        self, message: attrs_pb2.SetOwnAttrRequest, request: Request
    ) -> attrs_pb2.SetOwnAttrResponse:
        return await self.rpc_set_own_attr(message, self.get_rpc_context(request))

    @t.override
    def _iter_rpcs(self) -> "Iterator[StarletteProtobufRpc]":
        methods = ATTRS_SERVICE.methods_by_name
        yield StarletteProtobufRpc(
            method=methods["SetOwnAttr"], handler=self.set_own_attr
        )
