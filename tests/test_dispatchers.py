import asyncio
import typing as t
import unittest
from dataclasses import dataclass, field
from unittest import mock

from ingots.defaults.operations import (
    BaseOperation,
    OperationMetadata,
    Permissions,
)
from ingots.puer import Factories, Factory, Slot

from ingot_auth.__main__ import AuthMemoryProject, AuthMemoryUnit

from tests import ROOT


@dataclass(frozen=True, slots=True, kw_only=True)
class Record:
    """A name to record in the list, then the records after it."""

    name: str
    done: list[str] = field(repr=False)
    then: tuple["Record", ...] = ()


class RecordOperation(BaseOperation[Record, None]):
    """Records the name, then dispatches the records after it."""

    project: "TstProject"

    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(self, parameters: Record, metadata: OperationMetadata) -> None:
        if parameters.name == "failing":
            raise OSError(parameters.name)
        await asyncio.sleep(0.01)  # a shutdown not waiting for it is over before
        parameters.done.append(parameters.name)
        auth_unit = self.project.auth
        for record in parameters.then:
            await auth_unit.dispatcher.dispatch(auth_unit.op_record, record, metadata)
        if parameters.name == "c":
            self.project.events.publish(auth_unit.ev_recorded, parameters, metadata)


class SeeOperation(BaseOperation[Record, None]):
    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(self, parameters: Record, metadata: OperationMetadata) -> None:
        await asyncio.sleep(0.01)
        parameters.done.append(f"{parameters.name} seen")


class TstAuthUnit(AuthMemoryUnit):
    op_record = Factory(RecordOperation)
    ev_recorded = Factories[BaseOperation[Record, None]](SeeOperation)


class TstProject(AuthMemoryProject):
    auth = Slot(TstAuthUnit)


class MemoryDispatcherTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.logger = self.enterContext(
            mock.patch("ingots.defaults.operations.runner.logger")
        )
        self.project = TstProject()
        self.dispatcher = self.project.auth.dispatcher
        self.metadata = self.project.operations.create_metadata(caller=ROOT)
        self.done: list[str] = []

    async def dispatch(self, record: Record) -> None:
        auth_unit = self.project.auth
        await self.dispatcher.dispatch(auth_unit.op_record, record, self.metadata)

    async def test_an_operation_runs_after_its_dispatch_returns(self) -> None:
        await self.dispatch(Record(name="a", done=self.done))
        self.assertEqual(self.done, [])
        await self.dispatcher.join()
        self.assertEqual(self.done, ["a"])

    async def test_the_shutdown_waits_for_all_dispatched_then_their_events(
        self,
    ) -> None:
        # one dispatched by another too, whose event is published last of all
        last = Record(name="c", done=self.done)
        then = Record(name="b", done=self.done, then=(last,))
        await self.dispatch(Record(name="a", done=self.done, then=(then,)))
        async with asyncio.timeout(10):
            await self.project._do_shut_down()
        self.assertEqual(self.done, ["a", "b", "c", "c seen"])

    async def test_an_operation_failing_is_logged_and_fails_nothing_else(
        self,
    ) -> None:
        for name in ("failing", "a"):
            await self.dispatch(Record(name=name, done=self.done))
        await self.dispatcher.join()
        self.assertEqual(self.done, ["a"])
        [call] = self.logger.warning.call_args_list
        self.assertEqual(call.args[1], "RecordOperation")
        self.assertIsInstance(call.args[2], OSError)
