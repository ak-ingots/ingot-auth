"""
The step-up over gRPC: the service of the PIN, of a project that takes it,
bound by :class:`AuthGrpcPinBinding`.
"""

__all__ = ("AuthGrpcPinBinding", "AuthGrpcPinServicer")

from ingot_grpcio.grpc.services import GrpcService

from ingot_auth.api.step_up.pin.v1 import pin_pb2_grpc

from .pin import AuthGrpcPinServicer


class AuthGrpcPinBinding:
    auth_step_up_pin = GrpcService(pin_pb2_grpc.PinStub, AuthGrpcPinServicer)
