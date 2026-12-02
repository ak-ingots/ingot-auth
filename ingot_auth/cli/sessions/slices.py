"""The commands of the slices of the closed sessions, ``auth sessions slices``."""

__all__ = (
    "AuthDeleteSessionSliceCommand",
    "AuthListSessionSlicesCommand",
    "AuthSessionSlicesCommandsUnit",
)

import typing as t

from ingots.defaults.cli import CommandsUnit
from ingots.puer import Slot

from ingot_auth.slices import AuthDeleteSliceOperation, AuthListSlicesOperation

from ..slices import BaseAuthDeleteSliceCommand, BaseAuthListSlicesCommand

if t.TYPE_CHECKING:
    from ingots.puer import BoundFactory

    from ingot_auth.project import AuthProject


class AuthListSessionSlicesCommand(BaseAuthListSlicesCommand):
    cli_description = "Prints the slices of the closed sessions, the newest first."
    project: "AuthProject"

    @t.override
    def _get_operation(self) -> "BoundFactory[AuthListSlicesOperation]":
        return self.project.auth.sessions.slices.op_list


class AuthDeleteSessionSliceCommand(BaseAuthDeleteSliceCommand):
    cli_description = (
        "Deletes the oldest slice of the closed sessions, ended, its records with it."
    )
    project: "AuthProject"

    @t.override
    def _get_operation(self) -> "BoundFactory[AuthDeleteSliceOperation]":
        return self.project.auth.sessions.slices.op_delete


class AuthSessionSlicesCommandsUnit(CommandsUnit):
    cli_description = "The slices of the closed sessions, the record of the sign-ins."
    list = Slot(AuthListSessionSlicesCommand)
    delete = Slot(AuthDeleteSessionSliceCommand)
