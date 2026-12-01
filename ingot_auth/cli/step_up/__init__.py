"""
The commands of ``auth step-up``, of a project that takes a kind of its own:
it joins the group to the commands of its auth, as it joins the PIN to its
step-up::

    class AppAuthCommandsUnit(AuthCommandsUnit):
        step_up = Slot(AuthStepUpCommandsUnit)
"""

__all__ = ("AuthPinCommandsUnit", "AuthResetPinCommand", "AuthStepUpCommandsUnit")

from ingots.defaults.cli import CommandsUnit
from ingots.puer import Slot

from .pin import AuthPinCommandsUnit, AuthResetPinCommand


class AuthStepUpCommandsUnit(CommandsUnit):
    cli_description = "The step-up of a protected operation."
    pin = Slot(AuthPinCommandsUnit)
