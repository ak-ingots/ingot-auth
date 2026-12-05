"""The metadata over gRPC: its servicer and its binding."""

__all__ = ("AuthGrpcMetadataBinding", "AuthGrpcMetadataServicer")

import typing as t

from ingot_grpcio.grpc.services import GrpcService, GrpcServicer

from ingot_auth.api import AuthMetadataRpc
from ingot_auth.api.metadata.v1 import metadata_pb2, metadata_pb2_grpc

from .base import Context, GrpcAuthRpcContext

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject


class AuthGrpcMetadataServicer(
    AuthMetadataRpc, GrpcServicer, metadata_pb2_grpc.MetadataServicer
):
    """
    The metadata, of
    :class:`~ingot_auth.api.AuthMetadataRpc`, over gRPC.
    """

    project: "AuthProject"

    @t.override
    async def GetMetadata(
        self, request: metadata_pb2.GetMetadataRequest, context: Context
    ) -> metadata_pb2.GetMetadataResponse:
        return await self.rpc_get_metadata(request, GrpcAuthRpcContext(context))


class AuthGrpcMetadataBinding:
    auth_metadata = GrpcService(
        metadata_pb2_grpc.MetadataStub, AuthGrpcMetadataServicer
    )
