"""The servicer of the PIN of the profile of the caller, and of its reset."""

__all__ = ("AuthGrpcPinServicer",)

import typing as t

from ingot_auth.api import AuthPinRpcMixin
from ingot_auth.api.step_up.pin.v1 import pin_pb2, pin_pb2_grpc

from ..base import BaseAuthGrpcServicer, Context, GrpcAuthRpcContext


class AuthGrpcPinServicer(
    AuthPinRpcMixin, BaseAuthGrpcServicer, pin_pb2_grpc.PinServicer
):
    """The PIN, of :class:`~ingot_auth.api.AuthPinRpcMixin`, over gRPC."""

    @t.override
    async def SetOwnPin(
        self, request: pin_pb2.SetOwnPinRequest, context: Context
    ) -> pin_pb2.SetOwnPinResponse:
        return await self.rpc_set_own_pin(request, GrpcAuthRpcContext(context))

    @t.override
    async def ChangeOwnPin(
        self, request: pin_pb2.ChangeOwnPinRequest, context: Context
    ) -> pin_pb2.ChangeOwnPinResponse:
        return await self.rpc_change_own_pin(request, GrpcAuthRpcContext(context))

    @t.override
    async def DeleteOwnPin(
        self, request: pin_pb2.DeleteOwnPinRequest, context: Context
    ) -> pin_pb2.DeleteOwnPinResponse:
        return await self.rpc_delete_own_pin(request, GrpcAuthRpcContext(context))

    @t.override
    async def ResetPin(
        self, request: pin_pb2.ResetPinRequest, context: Context
    ) -> pin_pb2.ResetPinResponse:
        return await self.rpc_reset_pin(request, GrpcAuthRpcContext(context))
