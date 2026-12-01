"""The step-up over HTTP: the PIN of the profile of the caller."""

__all__ = ("AuthStarletteOwnPinEndpoint",)

import typing as t

from ingot_starlette.contrib.protobuf import StarletteProtobufRpc
from starlette.requests import Request

from ingot_auth.api import AuthPinRpcMixin
from ingot_auth.api.step_up.pin.v1 import pin_pb2

from .base import BaseAuthStarletteEndpoint

if t.TYPE_CHECKING:
    from collections.abc import Iterator

    from ingot_auth.project import AuthProject

SERVICE: t.Final = pin_pb2.DESCRIPTOR.services_by_name["Pin"]


class AuthStarletteOwnPinEndpoint(AuthPinRpcMixin, BaseAuthStarletteEndpoint):
    """
    The PIN of the caller of the token, of
    :class:`~ingot_auth.api.AuthPinRpcMixin`, of a project that takes it:
    ``POST /v1/ownPin:set``, ``POST /v1/ownPin:change``, ``POST
    /v1/ownPin:delete``. Its reset, for an operator, is served over gRPC
    alone.
    """

    project: "AuthProject"

    async def set_own_pin(
        self, message: pin_pb2.SetOwnPinRequest, request: Request
    ) -> pin_pb2.SetOwnPinResponse:
        return await self.rpc_set_own_pin(message, self.get_rpc_context(request))

    async def change_own_pin(
        self, message: pin_pb2.ChangeOwnPinRequest, request: Request
    ) -> pin_pb2.ChangeOwnPinResponse:
        return await self.rpc_change_own_pin(message, self.get_rpc_context(request))

    async def delete_own_pin(
        self, message: pin_pb2.DeleteOwnPinRequest, request: Request
    ) -> pin_pb2.DeleteOwnPinResponse:
        return await self.rpc_delete_own_pin(message, self.get_rpc_context(request))

    @t.override
    def _iter_rpcs(self) -> "Iterator[StarletteProtobufRpc]":
        methods = SERVICE.methods_by_name
        yield StarletteProtobufRpc(
            method=methods["SetOwnPin"], handler=self.set_own_pin
        )
        yield StarletteProtobufRpc(
            method=methods["ChangeOwnPin"], handler=self.change_own_pin
        )
        yield StarletteProtobufRpc(
            method=methods["DeleteOwnPin"], handler=self.delete_own_pin
        )
