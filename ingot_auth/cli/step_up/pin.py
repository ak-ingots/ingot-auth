"""
The commands of ``auth step-up pin``, of a project that takes the PIN: the
reset of the PIN of a profile, by an operator.
"""

__all__ = ("AuthPinCommandsUnit", "AuthResetPinCommand")

import argparse
import typing as t

from ingots.defaults.cli import CommandsUnit
from ingots.defaults.operations import BaseOperationCommand
from ingots.puer import Slot

from ingot_auth.step_up.pin import (
    AuthPinUnit,
    AuthResetPinOperation,
    AuthResetPinParameters,
)

if t.TYPE_CHECKING:
    from ingots.puer import BoundFactory

    from ingot_auth.project import AuthProject


class AuthResetPinCommand(BaseOperationCommand[AuthResetPinParameters, None]):
    cli_description = "Resets the PIN of a user, who sets a new one."
    cli_args: AuthResetPinParameters
    project: "AuthProject"

    @t.override
    @classmethod
    def _cli_prepare_parser(cls, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("pin_uid", metavar="uid")

    @t.override
    @classmethod
    def _cli_build_args(cls, namespace: argparse.Namespace) -> AuthResetPinParameters:
        return AuthResetPinParameters(profile_uid=namespace.pin_uid)

    @t.override
    def _get_operation(self) -> "BoundFactory[AuthResetPinOperation]":
        # the PIN is a slot of the project, none of the core: found by its path
        pin = self.project.auth.step_up.slots_find_entity("pin", AuthPinUnit)
        return pin.op_reset

    @t.override
    async def _run(self) -> None:
        await self.run_operation(self.cli_args)


class AuthPinCommandsUnit(CommandsUnit):
    cli_description = "The PIN of the users."
    reset = Slot(AuthResetPinCommand)
