"""The commands of the slices of the activity log, ``auth activities slices``."""

__all__ = (
    "AuthActivitySlicesCommandsUnit",
    "AuthDeleteActivitySliceCommand",
    "AuthListActivitySlicesCommand",
)

import typing as t

from ingots.defaults.cli import CommandsUnit
from ingots.puer import Slot

from ingot_auth.slices import AuthDeleteSliceOperation, AuthListSlicesOperation

from ..slices import BaseAuthDeleteSliceCommand, BaseAuthListSlicesCommand

if t.TYPE_CHECKING:
    from ingots.puer import BoundFactory

    from ingot_auth.project import AuthProject


class AuthListActivitySlicesCommand(BaseAuthListSlicesCommand):
    cli_description = "Prints the slices of the activity log, the newest first."
    project: "AuthProject"

    @t.override
    def _get_operation(self) -> "BoundFactory[AuthListSlicesOperation]":
        return self.project.auth.activities.slices.op_list


class AuthDeleteActivitySliceCommand(BaseAuthDeleteSliceCommand):
    cli_description = (
        "Deletes the oldest slice of the activity log, ended, its records with it."
    )
    project: "AuthProject"

    @t.override
    def _get_operation(self) -> "BoundFactory[AuthDeleteSliceOperation]":
        return self.project.auth.activities.slices.op_delete


class AuthActivitySlicesCommandsUnit(CommandsUnit):
    cli_description = "The slices of the activity log, its records by spans of time."
    list = Slot(AuthListActivitySlicesCommand)
    delete = Slot(AuthDeleteActivitySliceCommand)
