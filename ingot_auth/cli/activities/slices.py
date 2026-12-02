"""The commands of the slices of the activity log, ``auth activities slices``."""

__all__ = ("AuthActivitySlicesCommandsUnit", "AuthListActivitySlicesCommand")

import argparse
import typing as t

from ingots.defaults.cli import CommandsUnit
from ingots.defaults.operations import BaseOperationCommand
from ingots.puer import Slot

from ingot_auth.slices import AuthListSlicesOperation, AuthListSlicesParameters
from ingot_auth.storages import AuthSlice

if t.TYPE_CHECKING:
    from ingots.puer import BoundFactory

    from ingot_auth.project import AuthProject


class AuthListActivitySlicesCommand(
    BaseOperationCommand[AuthListSlicesParameters, tuple[AuthSlice, ...]]
):
    """
    Prints the slices of the log, one a line, the newest first: the uid, the
    start and the end, how many records, where the storage keeps it.
    """

    cli_description = "Prints the slices of the activity log, the newest first."
    cli_args: AuthListSlicesParameters
    project: "AuthProject"

    @t.override
    @classmethod
    def _cli_build_args(cls, namespace: argparse.Namespace) -> AuthListSlicesParameters:
        return AuthListSlicesParameters()

    @t.override
    def _get_operation(self) -> "BoundFactory[AuthListSlicesOperation]":
        return self.project.auth.activities.slices.op_list

    @t.override
    async def _run(self) -> None:
        for kept in await self.run_operation(self.cli_args):
            print(
                "\t".join(
                    (
                        kept.uid,
                        kept.since.isoformat(),
                        kept.until.isoformat(),
                        str(kept.count),
                        kept.location,
                    )
                )
            )


class AuthActivitySlicesCommandsUnit(CommandsUnit):
    cli_description = "The slices of the activity log, its records by spans of time."
    list = Slot(AuthListActivitySlicesCommand)
