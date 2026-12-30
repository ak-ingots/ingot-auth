"""The policy of a leaked password, on a service of its own, no network."""

import asyncio
import dataclasses
import hashlib
import http.server
import threading
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import Caller, Permissions
from ingots.puer import Factory, Slot, Unit

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.contrib.policies import AuthPwnedConfig, AuthPwnedPolicy
from ingot_auth.policies import AuthPolicyViolationError

LEAKED = "password123"
DIGEST = hashlib.sha1(LEAKED.encode()).hexdigest().upper()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Value:
    value: str = dataclasses.field(repr=False)


class PoliciesUnit(Unit):
    pwned = Factory(AuthPwnedPolicy)


class TstProject(AuthMemoryProject):
    policies = Slot(PoliciesUnit)


class PwnedServer(http.server.ThreadingHTTPServer):
    """The service: what it answers, once let to, and the requests it got."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), PwnedHandler)
        self.status = 200
        self.body = b""
        self.length: int | None = None
        self.requests: list[tuple[str, dict[str, str]]] = []
        self.arrived, self.released = threading.Event(), threading.Event()
        self.released.set()

    @t.override
    def handle_error(self, request: t.Any, client_address: t.Any) -> None:
        pass  # the policy waited no more


class PwnedHandler(http.server.BaseHTTPRequestHandler):
    server: PwnedServer

    def do_GET(self) -> None:
        self.server.requests.append((self.path, dict(self.headers)))
        self.server.arrived.set()
        self.server.released.wait(10)
        self.send_response(self.server.status)
        if self.server.length is not None:
            self.send_header("Content-Length", str(self.server.length))
        self.end_headers()
        self.wfile.write(self.server.body)

    @t.override
    def log_message(self, format: str, *args: t.Any) -> None:
        pass


class PwnedTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.server = PwnedServer()
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.released.set)
        self.config = AuthPwnedConfig(
            url=f"http://127.0.0.1:{self.server.server_port}/range/", timeout=5
        )
        self.project = TstProject()

    async def get_broken(self, value: str = LEAKED, **changes: t.Any) -> str | None:
        """The policy a password breaks, the config changed."""
        config = dataclasses.replace(self.config, **changes)
        operations_unit = self.project.operations
        caller = Caller(uid="anonymous", permissions=Permissions())
        with mock.patch.object(AuthPwnedPolicy, "CONFIG", config):
            try:
                await operations_unit.runner.run(
                    self.project.policies.pwned,
                    Value(value=value),
                    operations_unit.create_metadata(caller=caller),
                )
            except AuthPolicyViolationError as error:
                return error.policy
        return None

    async def test_a_password_is_refused_by_its_leaks(self) -> None:
        other = "0018A45C4D1DEF81644B54AB7F969B88D65"
        for body, min_count, broken in (
            (f"{other}:1\r\n{DIGEST[5:]}:2\r\n", 1, "pwned"),
            (f"{DIGEST[5:]}:2\r\n", 2, "pwned"),
            (f"{DIGEST[5:]}:2\r\n", 3, None),
            (f"{DIGEST[5:]}:0\r\n", 1, None),  # a line of the padding
            (f"{other}:7\r\n", 1, None),
            ("", 1, None),
        ):
            with self.subTest(body=body, min_count=min_count):
                self.server.body = body.encode()
                self.assertEqual(await self.get_broken(min_count=min_count), broken)

    async def test_the_service_is_told_five_characters_of_the_hash_alone(self) -> None:
        with self.assertLogs(level="DEBUG") as logs:
            await self.get_broken()
        ((path, headers),) = self.server.requests
        self.assertEqual(path, f"/range/{DIGEST[:5]}")
        self.assertEqual(
            {name: headers[name] for name in headers if name not in ("Host",)},
            {
                "Accept-Encoding": "identity",
                "Add-Padding": "true",
                "Connection": "close",
                "User-Agent": "ingot-auth",
            },
        )
        for secret in (LEAKED, DIGEST[5:]):
            self.assertNotIn(secret, "\n".join(logs.output))
        self.assertTrue(AuthPwnedConfig().url.startswith("https://"))

    async def test_a_service_failing_lets_through_unless_told(self) -> None:
        self.assertTrue(AuthPwnedConfig().is_fail_open)
        self.server.body = f"{DIGEST[5:]}:2\r\n".encode()
        self.server.status = 503
        with self.assertLogs("ingot_auth.contrib.policies.pwned", "WARNING") as logs:
            self.assertIsNone(await self.get_broken())
        for secret in (LEAKED, DIGEST[5:]):
            self.assertNotIn(secret, "\n".join(logs.output))
        self.assertEqual(await self.get_broken(is_fail_open=False), "pwned_unchecked")
        # silent, it is waited for no longer than the config tells
        self.server.status = 200
        self.server.released.clear()
        async with asyncio.timeout(4):
            broken = await self.get_broken(is_fail_open=False, timeout=0.1)
        self.assertEqual(broken, "pwned_unchecked")

    async def test_an_answer_broken_is_none(self) -> None:
        for body, length in ((b"\xff", None), (b"0018A45C", 100)):  # cut
            with self.subTest(body=body):
                self.server.body, self.server.length = body, length
                with self.assertLogs("ingot_auth.contrib.policies.pwned", "WARNING"):
                    self.assertIsNone(await self.get_broken())
                broken = await self.get_broken(is_fail_open=False)
                self.assertEqual(broken, "pwned_unchecked")

    async def test_a_wrong_config_is_not_taken_for_the_service(self) -> None:
        for changes in (
            {"url": "api.pwnedpasswords.com/range/"},
            {"url": "http://127.0.0.1:port/"},
            {"timeout": -1.0},
        ):
            with self.subTest(changes), self.assertRaises(Exception) as error:
                await self.get_broken(**changes)
            self.assertNotIsInstance(error.exception, OSError)

    async def test_the_loop_goes_on_while_the_service_answers(self) -> None:
        self.server.body = f"{DIGEST[5:]}:2\r\n".encode()
        self.server.released.clear()
        async with asyncio.TaskGroup() as group:
            check = group.create_task(self.get_broken())
            await asyncio.to_thread(self.server.arrived.wait, 10)
            self.server.released.set()  # not reached by a loop held
        self.assertEqual(check.result(), "pwned")
