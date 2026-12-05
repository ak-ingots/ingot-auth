"""The profiles over gRPC: the servicer of the profiles, and its binding."""

__all__ = ("AuthGrpcProfilesBinding", "AuthGrpcProfilesServicer")

from ingot_grpcio.grpc.services import GrpcService

from ingot_auth.api.profiles.v1 import profiles_pb2_grpc

from .profiles import AuthGrpcProfilesServicer


class AuthGrpcProfilesBinding:
    auth_profiles = GrpcService(
        profiles_pb2_grpc.ProfilesStub, AuthGrpcProfilesServicer
    )
