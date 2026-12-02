"""The commands of the slices of the activity log, ``auth activities slices``."""

__all__ = ("AuthActivitySlicesCommandsUnit", "AuthListActivitySlicesCommand")

import typing as t

from ingots.defaults.cli import CommandsUnit
from ingots.puer import Slot

from ingot_auth.slices import AuthListSlicesOperation

from ..slices import BaseAuthListSlicesCommand

if t.TYPE_CHECKING:
    from ingots.puer import BoundFactory

    from ingot_auth.project import AuthProject


class AuthListActivitySlicesCommand(BaseAuthListSlicesCommand):
    cli_description = "Prints the slices of the activity log, the newest first."
    project: "AuthProject"

    @t.override
    def _get_operation(self) -> "BoundFactory[AuthListSlicesOperation]":
        return self.project.auth.activities.slices.op_list


class AuthActivitySlicesCommandsUnit(CommandsUnit):
    cli_description = "The slices of the activity log, its records by spans of time."
    list = Slot(AuthListActivitySlicesCommand)
