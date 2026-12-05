"""The sessions over gRPC: of the caller's own, of a profile."""

__all__ = ("CLOSE_REASONS", "AuthGrpcSessionsServicer")

import typing as t

from ingot_auth.api import AuthSessionsRpc
from ingot_auth.api.sessions.rpcs import CLOSE_REASONS
from ingot_auth.api.sessions.v1 import sessions_pb2, sessions_pb2_grpc

from ..base import BaseAuthGrpcServicer, Context, GrpcAuthRpcContext


class AuthGrpcSessionsServicer(
    AuthSessionsRpc, BaseAuthGrpcServicer, sessions_pb2_grpc.SessionsServicer
):
    """
    The sessions, of
    :class:`~ingot_auth.api.AuthSessionsRpc`, over gRPC.
    """

    @t.override
    async def ListOwnSessions(
        self, request: sessions_pb2.ListOwnSessionsRequest, context: Context
    ) -> sessions_pb2.ListOwnSessionsResponse:
        return await self.rpc_list_own_sessions(request, GrpcAuthRpcContext(context))

    @t.override
    async def RevokeOwnSession(
        self, request: sessions_pb2.RevokeOwnSessionRequest, context: Context
    ) -> sessions_pb2.RevokeOwnSessionResponse:
        return await self.rpc_revoke_own_session(request, GrpcAuthRpcContext(context))

    @t.override
    async def RevokeOtherSessions(
        self, request: sessions_pb2.RevokeOtherSessionsRequest, context: Context
    ) -> sessions_pb2.RevokeOtherSessionsResponse:
        return await self.rpc_revoke_other_sessions(
            request, GrpcAuthRpcContext(context)
        )

    @t.override
    async def ListSessions(
        self, request: sessions_pb2.ListSessionsRequest, context: Context
    ) -> sessions_pb2.ListSessionsResponse:
        return await self.rpc_list_sessions(request, GrpcAuthRpcContext(context))

    @t.override
    async def ListClosedSessions(
        self, request: sessions_pb2.ListClosedSessionsRequest, context: Context
    ) -> sessions_pb2.ListClosedSessionsResponse:
        return await self.rpc_list_closed_sessions(request, GrpcAuthRpcContext(context))

    @t.override
    async def RevokeSessions(
        self, request: sessions_pb2.RevokeSessionsRequest, context: Context
    ) -> sessions_pb2.RevokeSessionsResponse:
        return await self.rpc_revoke_sessions(request, GrpcAuthRpcContext(context))

    @t.override
    async def SweepSessions(
        self, request: sessions_pb2.SweepSessionsRequest, context: Context
    ) -> sessions_pb2.SweepSessionsResponse:
        return await self.rpc_sweep_sessions(request, GrpcAuthRpcContext(context))
