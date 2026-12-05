"""The sign-in over gRPC: its answers."""

__all__ = ("AuthGrpcSignInBinding", "AuthGrpcSignInServicer", "build_sign_in_result")

import typing as t

from ingot_grpcio.grpc.services import GrpcService, GrpcServicer

from ingot_auth.api import AuthSignInRpc
from ingot_auth.api.results import build_sign_in_result
from ingot_auth.api.sign_in.v1 import sign_in_pb2, sign_in_pb2_grpc

from .base import Context, GrpcAuthRpcContext

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject


class AuthGrpcSignInServicer(
    AuthSignInRpc, GrpcServicer, sign_in_pb2_grpc.SignInServicer
):
    """
    The answers, of :class:`~ingot_auth.api.AuthSignInRpc`,
    over gRPC.
    """

    project: "AuthProject"

    @t.override
    async def AnswerSignIn(
        self, request: sign_in_pb2.AnswerSignInRequest, context: Context
    ) -> sign_in_pb2.AnswerSignInResponse:
        return await self.rpc_answer_sign_in(request, GrpcAuthRpcContext(context))


class AuthGrpcSignInBinding:
    auth_sign_in = GrpcService(sign_in_pb2_grpc.SignInStub, AuthGrpcSignInServicer)
