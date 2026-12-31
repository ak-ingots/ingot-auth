"""An attribute of its own set by a player: a transaction of its profile."""

import itertools
import typing as t

from ingots.perf import LoadClient, LoadGroup, PerfUnit
from ingots.puer import Slot

from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.api.profiles.attrs.v1 import attrs_pb2 as profile_attrs_pb2

from load import GamePerfProject, PlayersSeed, SeededPlayer, get_client
from scenarios.steps import bear


class Renaming(LoadClient["PerfProject", "RenamingGroup"]):
    @t.override
    async def asyncSetUp(self) -> None:
        seeded = self.group.seeded
        game = await get_client(self.project, seeded.is_second)
        self.attrs = game.auth_profiles_attrs
        self.metadata = bear(seeded.token)
        # another value every call, so that each one writes
        self.numbers = itertools.count()

    @t.override
    async def run(self) -> None:
        request = profile_attrs_pb2.SetOwnAttrRequest(
            value=attrs_pb2.AttrValue(
                name="auth.profiles.display_name",
                str_value=f"Player {next(self.numbers)}",
            )
        )
        async with self.measure("set-own-attr"):
            await self.attrs.SetOwnAttr(request, metadata=self.metadata)


class RenamingGroup(LoadGroup[SeededPlayer]):
    clients = (Renaming,)


class SetOwnAttrPerf(PerfUnit[SeededPlayer]):
    group = RenamingGroup
    seed = Slot(PlayersSeed)


class PerfProject(GamePerfProject):
    perf = Slot(SetOwnAttrPerf)
