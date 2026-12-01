"""
gRPC in the game: the server of the players and of its managers, the
services of the auth bound to it, the registries of the profiles those of a
manager, the errors encoded by the auth's policies.
"""

from ingot_grpcio.grpc import GrpcUnit
from ingot_grpcio.grpc.servers import DefaultGrpcServer, GrpcServersUnit
from ingots.puer import Slot

from ingot_auth.contrib.transports.grpcio import (
    AuthGrpcEmailCodeBinding,
    AuthGrpcErrorsUnit,
    AuthGrpcFlowsBinding,
    AuthGrpcMetadataBinding,
    AuthGrpcNicknameBinding,
    AuthGrpcPasswordBinding,
    AuthGrpcPinBinding,
    AuthGrpcProfileRegistriesBinding,
    AuthGrpcProfilesBinding,
    AuthGrpcSessionsBinding,
)


class AppGrpcServer(
    AuthGrpcMetadataBinding,
    AuthGrpcNicknameBinding,
    AuthGrpcPasswordBinding,
    AuthGrpcPinBinding,
    AuthGrpcEmailCodeBinding,
    AuthGrpcFlowsBinding,
    AuthGrpcProfileRegistriesBinding,
    AuthGrpcProfilesBinding,
    AuthGrpcSessionsBinding,
    DefaultGrpcServer,
):
    pass


class AppGrpcServersUnit(GrpcServersUnit):
    default = Slot(AppGrpcServer)


class AppGrpcUnit(GrpcUnit):
    errors = Slot(AuthGrpcErrorsUnit)
    servers = Slot(AppGrpcServersUnit)
