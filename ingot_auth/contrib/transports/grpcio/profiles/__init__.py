"""
The profiles over gRPC: the servicer of the profiles, that of the values of
their attributes, and their binding.
"""

__all__ = (
    "AuthGrpcProfileAttrsServicer",
    "AuthGrpcProfilesBinding",
    "AuthGrpcProfilesServicer",
)

from ingot_grpcio.grpc.services import GrpcService

from ingot_auth.api.profiles.attrs.v1 import attrs_pb2_grpc
from ingot_auth.api.profiles.v1 import profiles_pb2_grpc

from .attrs import AuthGrpcProfileAttrsServicer
from .profiles import AuthGrpcProfilesServicer


class AuthGrpcProfilesBinding:
    auth_profiles = GrpcService(
        profiles_pb2_grpc.ProfilesStub, AuthGrpcProfilesServicer
    )
    auth_profiles_attrs = GrpcService(
        attrs_pb2_grpc.AttrsStub, AuthGrpcProfileAttrsServicer
    )
