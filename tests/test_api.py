"""The API of the auth, its contract and its RPCs, of no transport."""

import subprocess
import sys
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import Caller

from ingot_auth.api import AuthSessionRpc, BaseAuthRpcContext, parse_bearer_token
from ingot_auth.callers import AuthCaller

ALICE: t.Final = AuthCaller(uid="a1", session_uid="s1", profile_hash="h1")
SHOP: t.Final = Caller(uid="shop")


class CookieRpc(AuthSessionRpc):
    """The calls of an application, authenticated its own way."""

    @t.override
    async def _rpc_authenticate(self, context: BaseAuthRpcContext) -> Caller:
        return ALICE if context.get_metadata("cookie") else SHOP


class AuthenticateTestCase(unittest.IsolatedAsyncioTestCase):
    async def test_a_way_of_the_application_tells_the_hash_all_the_same(self) -> None:
        for cookie, caller, told in (("c", ALICE, [mock.call("h1")]), (None, SHOP, [])):
            with self.subTest(caller.uid):
                context = mock.create_autospec(BaseAuthRpcContext, instance=True)
                context.get_metadata.return_value = cookie
                self.assertIs(await CookieRpc().rpc_authenticate(context), caller)
                self.assertEqual(context.set_profile_hash.mock_calls, told)


class ProtobufTestCase(unittest.TestCase):
    def test_it_needs_no_grpcio(self) -> None:
        # a process of its own: this one has imported grpc already
        code = (
            "import sys, ingot_auth.api; "
            "print(sorted({'grpc', 'ingot_grpcio'} & set(sys.modules)))"
        )
        done = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True
        )
        self.assertEqual(done.stdout.strip(), "[]")

    def test_parse_bearer_token(self) -> None:
        for authorization, token in (
            (None, None),
            ("Bearer abc", "abc"),
            ("bearer  abc ", "abc"),
            ("Basic abc", None),
            ("Bearer ", None),
            ("Bearer", None),
        ):
            with self.subTest(authorization=authorization):
                self.assertEqual(parse_bearer_token(authorization), token)
