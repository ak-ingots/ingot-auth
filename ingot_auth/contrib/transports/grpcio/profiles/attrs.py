"""The attributes of the profiles over gRPC."""

__all__ = ("AuthGrpcProfileAttrsServicer",)

import typing as t

from ingot_auth.api import AuthProfileAttrsRpc
from ingot_auth.api.profiles.attrs.v1 import attrs_pb2, attrs_pb2_grpc

from ..base import BaseAuthGrpcServicer, Context, GrpcAuthRpcContext


class AuthGrpcProfileAttrsServicer(
    AuthProfileAttrsRpc, BaseAuthGrpcServicer, attrs_pb2_grpc.AttrsServicer
):
    """
    The values of the attributes of the profiles, of
    :class:`~ingot_auth.api.AuthProfileAttrsRpc`, over gRPC.
    """

    @t.override
    async def SetOwnAttr(
        self, request: attrs_pb2.SetOwnAttrRequest, context: Context
    ) -> attrs_pb2.SetOwnAttrResponse:
        return await self.rpc_set_own_attr(request, GrpcAuthRpcContext(context))

    @t.override
    async def SetAttr(
        self, request: attrs_pb2.SetAttrRequest, context: Context
    ) -> attrs_pb2.SetAttrResponse:
        return await self.rpc_set_attr(request, GrpcAuthRpcContext(context))
