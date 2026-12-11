import unittest

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.storages import AuthProfileNotFoundError

from tests import ROOT, OperationsMixin


class OwnProfileTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    async def test_a_caller_of_no_session_has_no_profile(self) -> None:
        self.project = AuthMemoryProject()
        with self.assertRaises(AuthProfileNotFoundError):
            await self.run_operation(self.project.auth.profiles.op_get_own, None, ROOT)
