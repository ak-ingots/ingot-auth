"""
The command line of the game: those of the auth and of gRPC joined, ``auth
...`` the operator's, ``auth step-up pin`` with the PIN it takes, ``grpc
export`` the SDKs of the clients.
"""

from ingot_grpcio.cli import GrpcCliUnit
from ingots.puer import Slot

from ingot_auth.cli import AuthCliUnit, AuthCommandsUnit
from ingot_auth.cli.step_up import AuthStepUpCommandsUnit


class AppAuthCommandsUnit(AuthCommandsUnit):
    step_up = Slot(AuthStepUpCommandsUnit)


class AppCliUnit(AuthCliUnit, GrpcCliUnit):
    auth = Slot(AppAuthCommandsUnit)
