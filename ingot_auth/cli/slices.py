"""The base of the commands of the slices of an archive, ``auth * slices``."""

__all__ = ("BaseAuthDeleteSliceCommand", "BaseAuthListSlicesCommand")

import argparse
import typing as t

from ingots.defaults.operations import BaseOperationCommand

from ingot_auth.slices import AuthDeleteSliceParameters, AuthListSlicesParameters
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
            print(_build_line(kept))


class BaseAuthDeleteSliceCommand(
    BaseOperationCommand[AuthDeleteSliceParameters, AuthSlice]
):
    """
    Deletes the oldest slice of an archive, ended, its records with it, and
    prints it as the list does: export what is to be kept before.
    """

    cli_args: AuthDeleteSliceParameters

    @t.override
    @classmethod
    def _cli_prepare_parser(cls, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("slices_uid", metavar="uid")

    @t.override
    @classmethod
    def _cli_build_args(
        cls, namespace: argparse.Namespace
    ) -> AuthDeleteSliceParameters:
        return AuthDeleteSliceParameters(slice_uid=namespace.slices_uid)

    @t.override
    async def _run(self) -> None:
        print(_build_line(await self.run_operation(self.cli_args)))


def _build_line(kept: AuthSlice) -> str:
    return "\t".join(
        (
            kept.uid,
            kept.since.isoformat(),
            kept.until.isoformat(),
            str(kept.count),
            kept.location,
        )
    )
