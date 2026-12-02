"""The base of the commands of the slices of an archive, ``auth * slices``."""

__all__ = ("BaseAuthListSlicesCommand",)

import argparse
import typing as t

from ingots.defaults.operations import BaseOperationCommand

from ingot_auth.slices import AuthListSlicesParameters
from ingot_auth.storages import AuthSlice


class BaseAuthListSlicesCommand(
    BaseOperationCommand[AuthListSlicesParameters, tuple[AuthSlice, ...]]
):
    """
    Prints the slices of an archive, one a line, the newest first: the uid,
    the start and the end, how many records, where the storage keeps it.
    """

    cli_args: AuthListSlicesParameters

    @t.override
    @classmethod
    def _cli_build_args(cls, namespace: argparse.Namespace) -> AuthListSlicesParameters:
        return AuthListSlicesParameters()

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
