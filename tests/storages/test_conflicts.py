"""
The operations which write, on a storage whose every other commit fails on a
conflict: their own tests, passing whatever is run again.
"""

import typing as t
import unittest
from unittest import mock

from ingot_auth.contrib.storages.memory import AuthMemoryStorage
from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
)

from tests import find_activities

# the modules, as a test case imported by its name would run here again
from tests.access import test_members
from tests.methods import test_password_change
from tests.profiles import test_attrs
from tests.sessions import test_limit, test_operator, test_own, test_sessions
from tests.sign_in import test_sign_in
from tests.sign_out import test_sign_out
from tests.sign_up import test_sign_up
from tests.step_up import test_pin

if t.TYPE_CHECKING:
    from collections.abc import Awaitable, Callable


class Conflict(Exception):
    pass


class ConflictsMixin(unittest.TestCase):
    # what the other transaction of a conflict wrote
    meanwhile: "Callable[[], Awaitable[None]] | None" = None

    @t.override
    def setUp(self) -> None:
        commits = 0

        async def commit(storage: AuthMemoryStorage, transaction: object) -> None:
            nonlocal commits
            commits += 1
            if commits % 2:
                await storage._rollback(transaction)
                if self.meanwhile is not None:
                    await self.meanwhile()
                raise Conflict

        def is_conflict(storage: AuthMemoryStorage, error: BaseException) -> bool:
            return isinstance(error, Conflict)

        for cls, name, value in (
            (AuthMemoryStorage, "_commit", commit),
            (AuthMemoryStorage, "_is_conflict", is_conflict),
            (AuthMemoryStorage, "CONFLICT_DELAYS", (0.001,) * 3),
        ):
            self.enterContext(mock.patch.object(cls, name, value))
        super().setUp()


class SignUpConflictsTestCase(ConflictsMixin, test_sign_up.SignUpTestCase):
    pass


class SignInConflictsTestCase(ConflictsMixin, test_sign_in.SignInTestCase):
    pass


class SignOutConflictsTestCase(ConflictsMixin, test_sign_out.SignOutTestCase):
    pass


class SessionsConflictsTestCase(ConflictsMixin, test_sessions.SessionsTestCase):
    pass


class SessionsLimitConflictsTestCase(ConflictsMixin, test_limit.LimitTestCase):
    pass


class OwnSessionsConflictsTestCase(ConflictsMixin, test_own.OwnSessionsTestCase):
    pass


class OperatorConflictsTestCase(ConflictsMixin, test_operator.OperatorTestCase):
    pass


class ChangePasswordConflictsTestCase(
    ConflictsMixin, test_password_change.ChangePasswordTestCase
):
    pass


class PinConflictsTestCase(ConflictsMixin, test_pin.PinTestCase):
    async def test_a_pin_set_meanwhile_is_updated(self) -> None:
        async def write() -> None:
            await self.project.auth.storage.profiles.pins.put("b1", "hash")

        self.meanwhile = write
        await self.set_pin(self.bob)
        query = AuthActivityQuery(entity_type="auth.step_up.pin")
        records = await find_activities(self.project, query)
        self.assertEqual(
            [record.action for record in records], [AuthActivityAction.UPDATE]
        )


class AttrsConflictsTestCase(ConflictsMixin, test_attrs.ProfileAttrsTestCase):
    async def test_the_old_value_is_the_one_replaced(self) -> None:
        attr = self.profiles.display_name

        async def write() -> None:
            storage = self.project.auth.storage.profiles
            await storage.set_attr_value("a1", attr.full_name, "Bob")

        self.meanwhile = write
        await self.set(attr, "a1", "Alice")
        await self.project.events.join()
        self.assertEqual(
            [(event.old, event.new) for event in test_attrs.SEEN], [("Bob", "Alice")]
        )


class MembersConflictsTestCase(ConflictsMixin, test_members.MembersTestCase):
    pass
