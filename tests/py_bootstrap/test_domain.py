"""The bootstraps of the domain: the starters they build are formatted and run."""

import subprocess
import sys
import typing as t
import unittest
from importlib.util import find_spec
from pathlib import Path

from py_bootstrap.discovery import load
from py_bootstrap.errors import BootstrapError, InvalidParamError
from py_bootstrap.plan import make_plan
from py_bootstrap.testing import BootstrapContractMixin, built

black = __import__("black") if find_spec("black") else None

WEB = "ingot-auth/web"
GAME = "ingot-auth/game"

FLAT: dict[str, str] = {}
ONE = {"name": "shop"}
PACKAGE = {"name": "demo-shop", "parent": "shop"}
LONG = {"name": "payment-gateway-adapter", "parent": "ingot_shop.contrib"}

# what the preset of both picks of the catalogue, by its place
STACK = {
    "auth.storage.profiles": "AuthMongoDbProfilesStorage",
    "auth.storage.activities.slicing": "AuthMonthlySlicing",
    "auth.storage.sessions.closed.slicing": "AuthMonthlySlicing",
    "auth.cache": "AuthRedisCache",
    "auth.dispatcher": "AuthMemoryDispatcher",
    "auth.methods.email_code": "AuthEmailCodeMethod",
    "auth.sessions.lifetime": "AuthSlidingFixedLifetime",
    "auth.sessions.limit": "AuthEvictOldestLimit",
    "auth.sign_in.timing": "AuthFloorTiming",
    "auth.activities.failure": "AuthStrictActivityFailure",
    "mail.mailer": "AiosmtplibMailer",
}
WEB_STACK = {**STACK, "starlette.errors": "AuthStarletteErrorsUnit"}
GAME_STACK = {
    **STACK,
    "auth.methods.nickname": "AuthNicknameMethod",
    "auth.profiles.display_name": "AuthDisplayNameAttrUnit",
    "auth.step_up.setup": "AuthEveryCallGuard",
    "cli.auth.step_up": "AuthStepUpCommandsUnit",
    "grpc.errors": "AuthGrpcErrorsUnit",
}
LOGGERS = {"ingot_auth", "ingot_mail", "ingot_pymongo", "ingot_redis"}

# neither needs a server: the metadata, open, and the refusal of a visitor
WEB_CALLS = """
from starlette.testclient import TestClient
from {package}asgi import app

with TestClient(app) as client:
    metadata = client.get("/api/auth/v1/metadata").json()
    refused = client.get("/api/auth/v1/ownProfile")
    middleware = app.project.starlette.api._iter_middleware()
    print([method["name"] for method in metadata["methods"]])
    print([kind["name"] for kind in metadata["step_up"]["kinds"]])
    print(refused.status_code, refused.json()["reason"])
    print([entry.cls.__name__ for entry in middleware])
"""
GAME_CALLS = """
import socket
import grpc
from ingot_auth.api.metadata.v1 import metadata_pb2, metadata_pb2_grpc
from ingot_auth.api.sessions.v1 import sessions_pb2, sessions_pb2_grpc
from ingots.testing import ProjectFixture, ProjectTestCase
from {package}project import {name}Project

with socket.socket() as probe:
    probe.bind(("127.0.0.1", 0))
    port = str(probe.getsockname()[1])

class CallsTestCase(ProjectTestCase):
    project = ProjectFixture(
        {name}Project,
        configs={{"GRPC_DEFAULT_LISTEN_HOST": "127.0.0.1", "GRPC_DEFAULT_PORT": port}},
    )

    async def test_calls(self):
        await self.project.grpc.servers.default
        async with grpc.aio.insecure_channel("127.0.0.1:" + port) as channel:
            metadata = await metadata_pb2_grpc.MetadataStub(channel).GetMetadata(
                metadata_pb2.GetMetadataRequest(), timeout=10
            )
            print([method.name for method in metadata.methods])
            print([kind.name for kind in metadata.step_up.kinds])
            password = self.project.auth.methods.password
            print(password.hasher_default.SCRYPT_LOG_N)
            with self.assertRaises(grpc.aio.AioRpcError) as caught:
                await sessions_pb2_grpc.SessionsStub(channel).ListOwnSessions(
                    sessions_pb2.ListOwnSessionsRequest(), timeout=10
                )
            print(caught.exception.code().name)
"""


def run_python(root: Path, *argv: str) -> "subprocess.CompletedProcess[str]":
    done = subprocess.run(
        [sys.executable, *argv], cwd=root, capture_output=True, text=True, timeout=60
    )
    if done.returncode:
        raise AssertionError(done.stderr)
    return done


def get_steps(reference: str, params: dict[str, str]) -> str:
    return "\n".join(make_plan(load(reference), Path("nowhere"), params).next_steps)


class DomainTestCase(BootstrapContractMixin, unittest.TestCase):
    DOMAIN = "ingot-auth"
    PARAMS = {WEB: PACKAGE, GAME: PACKAGE}

    def test_the_files_built_are_formatted(self) -> None:
        for reference in (WEB, GAME):
            for params in (FLAT, ONE, PACKAGE):
                with self.subTest(reference, params=params):
                    with built(reference, params) as out:
                        for path in sorted(out.rglob("*.py")):
                            text = path.read_text()
                            for number, line in enumerate(text.splitlines(), 1):
                                self.assertLessEqual(
                                    len(line), 88, f"{path.name}:{number}"
                                )
                            if black is not None:
                                formatted = black.format_str(text, mode=black.Mode())
                                self.assertEqual(text, formatted, path.name)

    def test_a_name_no_package_may_have_is_refused(self) -> None:
        for reference in (WEB, GAME):
            for name in ("Demo", "demo shop", "1demo", "demo--shop", "-demo"):
                with self.subTest(reference, name=name):
                    with self.assertRaises(InvalidParamError):
                        make_plan(load(reference), Path("nowhere"), {"name": name})
            with (
                self.subTest(reference),
                self.assertRaisesRegex(BootstrapError, "needs a `name`"),
            ):
                make_plan(load(reference), Path("nowhere"), {"parent": "shop"})

    def test_the_next_steps_tell_what_is_left(self) -> None:
        run = "components run-forever --component grpc.servers.default"
        for reference, params, told in (
            (
                WEB,
                PACKAGE,
                (
                    "ingot-auth[web]",
                    "python -m shop.demo_shop settings list",
                    "uvicorn shop.demo_shop.asgi:app",
                ),
            ),
            (WEB, ONE, ("python -m shop settings list",)),
            (WEB, FLAT, ("python . settings list", "uvicorn asgi:app")),
            (
                GAME,
                PACKAGE,
                (
                    "ingot-auth[game]",
                    "python -m shop.demo_shop settings list",
                    f"python -m shop.demo_shop {run}",
                ),
            ),
            (GAME, FLAT, ("python . settings list", f"python . {run}")),
        ):
            with self.subTest(reference, params=params):
                text = get_steps(reference, params)
                self.assertNotRegex(text, r"@[A-Z_]+@")
                for part in told:
                    self.assertIn(part, text)
                # to install comes first, before the steps of the include
                self.assertLess(text.index("Install"), text.index("Each new folder"))


@unittest.skipUnless(find_spec("aiosmtplib"), "no mailer of the extras game and web")
class ProjectTestCase(unittest.TestCase):
    def assert_runs(
        self,
        reference: str,
        params: dict[str, str],
        package: str,
        name: str,
        stack: dict[str, str],
        calls: str,
        *runner: str,
    ) -> list[str]:
        """The project has its units and passes its tests; what its calls print."""
        with built(reference, params) as out:
            for path in list(out.rglob("*.py")):  # as the next steps ask for
                for folder in path.relative_to(out).parents[:-1]:
                    (out / folder / "__init__.py").touch()
            tests = run_python(
                out, "-m", "unittest", "discover", "-s", "tests", "-t", "."
            )
            self.assertRegex(tests.stderr, r"Ran 3 tests")
            command = ("-m", package.rstrip(".")) if package else (".",)
            configs = run_python(out, *command, "settings", "list").stdout
            for config in (
                "MONGODB_DEFAULT_HOST",
                "REDIS_DEFAULT_HOST",
                "MAIL_SMTP_HOST",
                "AUTH_SIGN_IN_EMAIL_CODE_ENABLED",
            ):
                self.assertIn(config, configs)
            show = (
                f"import operator; from {package}project import {name}Project\n"
                f"project = {name}Project()\n"
                f"for place in {list(stack)}:\n"
                "    print(place, type(operator.attrgetter(place)(project)).__name__)\n"
                "print(project.env_configs_prefix)\n"
                "print(project.auth.step_up.pin.hasher.SCRYPT_LOG_N)\n"
                "print(*project.logging.build_loggers())\n"
            )
            *places, prefix, scrypt, loggers = run_python(
                out, "-c", show
            ).stdout.splitlines()
            self.assertEqual(dict(line.split() for line in places), stack)
            # one of a flat application is its own, a package takes the shared
            self.assertEqual(prefix, "INGOT" if package else "APP")
            self.assertEqual(scrypt, "14")
            own = package.rstrip(".") or "extensions"
            self.assertLessEqual(LOGGERS | {own}, set(loggers.split()))
            (out / "calls.py").write_text(calls.format(package=package, name=name))
            return run_python(out, *runner, "calls").stdout.splitlines()

    def test_the_site_built_serves_the_auth(self) -> None:
        cases: tuple[tuple[dict[str, str], str, str], ...] = (
            (FLAT, "", "App"),
            (PACKAGE, "shop.demo_shop.", "DemoShop"),
            (
                LONG,
                "ingot_shop.contrib.payment_gateway_adapter.",
                "PaymentGatewayAdapter",
            ),
        )
        for params, package, name in cases:
            with self.subTest(package):
                shown = self.assert_runs(
                    WEB, params, package, name, WEB_STACK, WEB_CALLS, "-m"
                )
                self.assertEqual(
                    shown[-4:],
                    [
                        "['email_code']",
                        "['password', 'pin']",
                        "403 PERMISSION_DENIED",
                        "['AuthStarletteProfileHashMiddleware']",
                    ],
                )

    @t.no_type_check
    def test_the_game_built_serves_the_auth(self) -> None:
        for params, package, name in (
            (FLAT, "", "App"),
            (PACKAGE, "shop.demo_shop.", "DemoShop"),
        ):
            with self.subTest(package):
                shown = self.assert_runs(
                    GAME,
                    params,
                    package,
                    name,
                    GAME_STACK,
                    GAME_CALLS,
                    "-m",
                    "unittest",
                )
                self.assertEqual(
                    shown[-4:],
                    [
                        "['nickname', 'email_code']",
                        "['password', 'pin']",
                        "14",
                        "PERMISSION_DENIED",
                    ],
                )
