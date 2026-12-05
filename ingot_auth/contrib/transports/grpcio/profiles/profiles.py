"""The profiles themselves over gRPC: that of the caller."""

__all__ = ("AuthGrpcProfilesServicer",)

import typing as t

from ingot_auth.api import AuthProfilesRpc
from ingot_auth.api.profiles.v1 import profiles_pb2, profiles_pb2_grpc

from ..base import BaseAuthGrpcServicer, Context, GrpcAuthRpcContext


class AuthGrpcProfilesServicer(
    AuthProfilesRpc, BaseAuthGrpcServicer, profiles_pb2_grpc.ProfilesServicer
):
    """
    The profiles, of
    :class:`~ingot_auth.api.AuthProfilesRpc`, over gRPC.
    """

    @t.override
    async def GetOwnProfile(
        self, request: profiles_pb2.GetOwnProfileRequest, context: Context
    ) -> profiles_pb2.GetOwnProfileResponse:
        return await self.rpc_get_own_profile(request, GrpcAuthRpcContext(context))
