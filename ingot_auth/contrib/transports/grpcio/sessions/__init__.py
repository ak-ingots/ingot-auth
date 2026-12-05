"""
The sessions over gRPC: the servicer of the sessions of the caller's own,
that of their slices, and the binding.
"""

__all__ = (
    "AuthGrpcSessionSlicesServicer",
    "AuthGrpcSessionsBinding",
    "AuthGrpcSessionsServicer",
)

from ingot_grpcio.grpc.services import GrpcService

from ingot_auth.api.sessions.slices.v1 import slices_pb2_grpc
from ingot_auth.api.sessions.v1 import sessions_pb2_grpc

from .sessions import AuthGrpcSessionsServicer
from .slices import AuthGrpcSessionSlicesServicer


class AuthGrpcSessionsBinding:
    auth_sessions = GrpcService(
        sessions_pb2_grpc.SessionsStub, AuthGrpcSessionsServicer
    )
    auth_session_slices = GrpcService(
        slices_pb2_grpc.SlicesStub, AuthGrpcSessionSlicesServicer
    )
