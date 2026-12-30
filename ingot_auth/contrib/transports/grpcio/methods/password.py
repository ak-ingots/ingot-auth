"""The servicer of the password of the profile of the caller."""

__all__ = ("AuthGrpcPasswordServicer",)

import typing as t

from ingot_auth.api import AuthPasswordRpc
from ingot_auth.api.methods.password.v1 import password_pb2, password_pb2_grpc

from ..base import BaseAuthGrpcServicer, Context, GrpcAuthRpcContext


class AuthGrpcPasswordServicer(
    AuthPasswordRpc, BaseAuthGrpcServicer, password_pb2_grpc.PasswordServicer
):
    """
    The change of the password of the caller, of
    :class:`~ingot_auth.api.AuthPasswordRpc`, over gRPC.
    """

    @t.override
    async def ChangeOwnPassword(
        self, request: password_pb2.ChangeOwnPasswordRequest, context: Context
    ) -> password_pb2.ChangeOwnPasswordResponse:
        return await self.rpc_change_own_password(request, GrpcAuthRpcContext(context))
