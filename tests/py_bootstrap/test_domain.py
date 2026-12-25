import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from py_bootstrap.discovery import load
from py_bootstrap.errors import (
    BootstrapError,
    InvalidParamError,
    UnknownParamError,
)
from py_bootstrap.plan import make_plan
from py_bootstrap.testing import BootstrapContractMixin, built

import ingot_auth.py_bootstrap.game  # noqa: F401
import ingot_auth.py_bootstrap.web  # noqa: F401

black = __import__("black") if find_spec("black") else None

WEB = "ingot-auth/web"
GAME = "ingot-auth/game"

PACKAGE = {"name": "demo-shop", "parent": "shop"}
FLAT: dict[str, str] = {}
ONE = {"name": "shop"}
LONG = {"name": "payment-gateway-adapter", "parent": "ingot_shop.contrib"}

AUTH_COMMON = (
    "AuthMongoDbStorage",
    "AuthRedisCache",
    "AuthMemoryDispatcher",
    "AuthSlidingFixedLifetime",
    "AuthEvictOldestLimit",
    "AuthFloorTiming",
    "AuthStrictActivityFailure",
    "AuthMonthlySlicing",
    "AuthPinUnit",
)


class DomainTestCase(BootstrapContractMixin, unittest.TestCase):
    DOMAIN = "ingot-auth"
    PARAMS = {WEB: PACKAGE, GAME: PACKAGE}


class StartersTestCase(unittest.TestCase):
    """Run for the web and the game, the two starters of the domain."""

    UNITS = {
        WEB: ("auth", "logging", "mail", "settings", "starlette"),
        GAME: ("auth", "cli", "grpcio", "logging", "mail", "settings"),
    }
    BASES = {
        WEB: "(AuthProject, StarletteProject, MongoDbProject, RedisProject)",
        GAME: "(AuthProject, GrpcProject, MongoDbProject, RedisProject)",
    }

    def test_a_package_has_the_files_of_the_project_in_its_parent(self) -> None:
        for ref, units in self.UNITS.items():
            with self.subTest(ref=ref), built(ref, PACKAGE) as out:
                package = out / "shop/demo_shop"
                for name in ("project.py", "__init__.py", "__main__.py"):
                    self.assertTrue((package / name).is_file(), name)
                for name in units:
                    self.assertTrue((package / f"{name}.py").is_file(), name)
                self.assertTrue((out / "tests/demo_shop/test_project.py").is_file())

    def test_a_flat_application_has_its_units_in_extensions(self) -> None:
        for ref, units in self.UNITS.items():
            with self.subTest(ref=ref), built(ref, FLAT) as out:
                self.assertTrue((out / "project.py").is_file())
                self.assertTrue((out / "__main__.py").is_file())
                for name in units:
                    self.assertTrue((out / "extensions" / f"{name}.py").is_file(), name)
                self.assertFalse((out / "__init__.py").exists())

    def test_the_project_is_on_the_auth_the_transport_and_the_backends(self) -> None:
        for ref, bases in self.BASES.items():
            with self.subTest(ref=ref), built(ref, PACKAGE) as out:
                text = (out / "shop/demo_shop/project.py").read_text()
                self.assertIn(f"class DemoShopProject{bases}:", text)

    def test_the_project_slots_its_units_by_the_name(self) -> None:
        for ref, units in self.UNITS.items():
            with self.subTest(ref=ref), built(ref, PACKAGE) as out:
                text = (out / "shop/demo_shop/project.py").read_text()
                for unit in units:
                    self.assertIn(f"from .{unit} import DemoShop", text)
                self.assertIn("auth = Slot(DemoShopAuthUnit)", text)
                self.assertIn("settings = Slot(DemoShopSettingsUnit)", text)

    def test_the_env_prefix_is_set_in_a_flat_application_only(self) -> None:
        for ref in self.UNITS:
            with self.subTest(ref=ref):
                with built(ref, FLAT) as out:
                    flat = (out / "project.py").read_text()
                with built(ref, PACKAGE) as out:
                    package = (out / "shop/demo_shop/project.py").read_text()
                self.assertIn('env_configs_prefix = "APP"', flat)
                self.assertIn("class AppProject(", flat)
                self.assertNotIn("env_configs_prefix =", package)

    def test_the_files_of_ingots_project_are_not_overwritten_by_ours(self) -> None:
        for ref in self.UNITS:
            with self.subTest(ref=ref), built(ref, PACKAGE) as out:
                main = (out / "shop/demo_shop/__main__.py").read_text()
                self.assertIn("CommandRunner(DemoShopProject)", main)

    def test_the_auth_preset_is_on_mongodb_redis_and_memory(self) -> None:
        for ref in self.UNITS:
            with self.subTest(ref=ref), built(ref, PACKAGE) as out:
                text = (out / "shop/demo_shop/auth.py").read_text()
                self.assertIn("class DemoShopAuthUnit(AuthUnit):", text)
                self.assertIn("class DemoShopStorage(AuthMongoDbStorage):", text)
                self.assertIn("storage = Slot(DemoShopStorage)", text)
                self.assertIn("cache = Slot(AuthRedisCache)", text)
                self.assertIn("dispatcher = Slot(AuthMemoryDispatcher)", text)
                for name in AUTH_COMMON:
                    self.assertIn(name, text)

    def test_the_sessions_the_floor_and_the_activities_are_set(self) -> None:
        for ref in self.UNITS:
            with self.subTest(ref=ref), built(ref, PACKAGE) as out:
                text = (out / "shop/demo_shop/auth.py").read_text()
                self.assertIn("lifetime = Slot(AuthSlidingFixedLifetime)", text)
                self.assertIn("limit = Slot(AuthEvictOldestLimit)", text)
                self.assertIn("timing = Slot(AuthFloorTiming)", text)
                self.assertIn("failure = Slot(AuthStrictActivityFailure)", text)
                self.assertIn("sessions = Slot(DemoShopSessionsUnit)", text)
                self.assertIn("sign_in = Slot(DemoShopSignInUnit)", text)
                self.assertIn("activities = Slot(DemoShopActivitiesUnit)", text)

    def test_the_step_up_has_a_pin(self) -> None:
        for ref in self.UNITS:
            with self.subTest(ref=ref), built(ref, PACKAGE) as out:
                text = (out / "shop/demo_shop/auth.py").read_text()
                self.assertIn("class DemoShopStepUpUnit(AuthStepUpUnit):", text)
                self.assertIn("pin = Slot(DemoShopPin)", text)
                self.assertIn("step_up = Slot(DemoShopStepUpUnit)", text)

    def test_the_mail_is_sent_by_smtp(self) -> None:
        for ref in self.UNITS:
            with self.subTest(ref=ref), built(ref, PACKAGE) as out:
                text = (out / "shop/demo_shop/mail.py").read_text()
                self.assertIn("class DemoShopMailUnit(MailUnit):", text)
                self.assertIn("mailer = Slot(AiosmtplibMailer)", text)

    def test_the_test_is_the_one_of_the_project(self) -> None:
        for ref in self.UNITS:
            with self.subTest(ref=ref), built(ref, PACKAGE) as out:
                text = (out / "tests/demo_shop/test_project.py").read_text()
                self.assertIn("from shop.demo_shop import DemoShopProject", text)

    def test_the_classes_of_a_long_name_are_all_made(self) -> None:
        for ref in self.UNITS:
            with self.subTest(ref=ref), built(ref, LONG) as out:
                text = (
                    out / "ingot_shop/contrib/payment_gateway_adapter/auth.py"
                ).read_text()
                self.assertIn("class PaymentGatewayAdapterAuthUnit(AuthUnit):", text)


class WebTestCase(unittest.TestCase):
    def test_the_methods_are_the_email_code_alone(self) -> None:
        with built(WEB, PACKAGE) as out:
            text = (out / "shop/demo_shop/auth.py").read_text()
        self.assertIn("class DemoShopMethodsUnit(AuthMethodsUnit):", text)
        self.assertIn("email_code = Slot(AuthEmailCodeMethod)", text)
        self.assertNotIn("AuthNicknameMethod", text)
        self.assertNotIn("AuthPassword)", text)

    def test_the_transport_serves_the_api_of_the_auth_over_starlette(self) -> None:
        with built(WEB, PACKAGE) as out:
            text = (out / "shop/demo_shop/starlette.py").read_text()
            project = (out / "shop/demo_shop/project.py").read_text()
        self.assertIn("class DemoShopStarletteUnit(StarletteUnit):", text)
        self.assertIn('Mount("/auth"', text)
        self.assertIn("starlette = Slot(DemoShopStarletteUnit)", project)

    def test_the_asgi_application_runs_the_project(self) -> None:
        with built(WEB, PACKAGE) as out:
            text = (out / "shop/demo_shop/asgi.py").read_text()
        self.assertIn("from .project import DemoShopProject", text)
        self.assertIn("app = StarletteRunner(DemoShopProject)", text)

    def test_the_asgi_of_a_flat_application_imports_the_project_by_its_name(
        self,
    ) -> None:
        with built(WEB, FLAT) as out:
            text = (out / "asgi.py").read_text()
        self.assertIn("from project import AppProject", text)
        self.assertIn("app = StarletteRunner(AppProject)", text)

    def test_there_is_no_command_line_nor_grpc(self) -> None:
        with built(WEB, PACKAGE) as out:
            names = {p.name for p in out.rglob("*.py")}
        self.assertNotIn("cli.py", names)
        self.assertNotIn("grpcio.py", names)


class GameTestCase(unittest.TestCase):
    def test_the_methods_are_a_nickname_a_password_and_the_email_code(self) -> None:
        with built(GAME, PACKAGE) as out:
            text = (out / "shop/demo_shop/auth.py").read_text()
        self.assertIn("nickname = Slot(AuthNicknameMethod)", text)
        self.assertIn("password = Slot(DemoShopPassword)", text)
        self.assertIn("email_code = Slot(AuthEmailCodeMethod)", text)

    def test_the_step_up_is_asked_on_every_call(self) -> None:
        with built(GAME, PACKAGE) as out:
            text = (out / "shop/demo_shop/auth.py").read_text()
        self.assertIn("setup = Slot(AuthEveryCallGuard)", text)

    def test_the_profile_has_a_display_name(self) -> None:
        with built(GAME, PACKAGE) as out:
            text = (out / "shop/demo_shop/auth.py").read_text()
        self.assertIn("display_name = Slot(AuthDisplayNameAttrUnit)", text)

    def test_the_transport_binds_the_services_of_the_auth_on_grpc(self) -> None:
        with built(GAME, PACKAGE) as out:
            text = (out / "shop/demo_shop/grpcio.py").read_text()
            project = (out / "shop/demo_shop/project.py").read_text()
        self.assertIn("class DemoShopGrpcUnit(GrpcUnit):", text)
        self.assertIn("class DemoShopGrpcServer(", text)
        self.assertIn("AuthGrpcPasswordBinding", text)
        self.assertIn("grpc = Slot(DemoShopGrpcUnit)", project)

    def test_the_command_line_joins_the_commands_of_the_auth_and_of_grpc(self) -> None:
        with built(GAME, PACKAGE) as out:
            text = (out / "shop/demo_shop/cli.py").read_text()
            project = (out / "shop/demo_shop/project.py").read_text()
        self.assertIn("class DemoShopCliUnit(AuthCliUnit, GrpcCliUnit):", text)
        self.assertIn("cli = Slot(DemoShopCliUnit)", project)

    def test_there_is_no_asgi_nor_starlette(self) -> None:
        with built(GAME, PACKAGE) as out:
            names = {p.name for p in out.rglob("*.py")}
        self.assertNotIn("asgi.py", names)
        self.assertNotIn("starlette.py", names)


class NextStepsTestCase(unittest.TestCase):
    EXTRAS = {WEB: "ingot-auth[web]", GAME: "ingot-auth[game]"}

    def steps(self, ref: str, params: dict[str, str]) -> str:
        with tempfile.TemporaryDirectory() as name:
            plan = make_plan(load(ref), Path(name), params)
        self.assertTrue(plan.next_steps)
        return "\n".join(plan.next_steps)

    def test_the_next_steps_are_told_filled_in(self) -> None:
        for ref in self.EXTRAS:
            for params in (PACKAGE, FLAT, ONE, LONG):
                with self.subTest(ref=ref, params=params):
                    self.assertNotRegex(self.steps(ref, params), r"@[A-Z_]+@")

    def test_the_next_steps_name_the_extras_to_install(self) -> None:
        for ref, extra in self.EXTRAS.items():
            with self.subTest(ref=ref):
                self.assertIn(extra, self.steps(ref, PACKAGE))

    def test_the_steps_of_this_bootstrap_come_before_the_ones_of_the_include(
        self,
    ) -> None:
        for ref, extra in self.EXTRAS.items():
            with self.subTest(ref=ref):
                text = self.steps(ref, PACKAGE)
                self.assertLess(text.index(extra), text.index("Each new folder"))
                self.assertLess(
                    text.index(extra), text.rindex("python -m shop.demo_shop")
                )

    def test_the_command_to_run_is_the_one_of_the_name(self) -> None:
        cases = (
            (PACKAGE, "python -m shop.demo_shop settings list"),
            (FLAT, "python . settings list"),
            (ONE, "python -m shop settings list"),
        )
        for ref in self.EXTRAS:
            for params, command in cases:
                with self.subTest(ref=ref, params=params):
                    self.assertIn(command, self.steps(ref, params))

    def test_the_web_steps_tell_how_to_serve_the_site(self) -> None:
        self.assertIn("uvicorn shop.demo_shop.asgi:app", self.steps(WEB, PACKAGE))
        self.assertIn("uvicorn asgi:app", self.steps(WEB, FLAT))

    def test_the_game_steps_tell_how_to_serve_the_players(self) -> None:
        text = self.steps(GAME, PACKAGE)
        self.assertIn("grpc.servers.default", text)
        self.assertIn(
            "python -m shop.demo_shop components run-forever "
            "--component grpc.servers.default",
            text,
        )


class ParamsTestCase(unittest.TestCase):
    def test_only_the_name_and_the_parent_are_params(self) -> None:
        for ref in (WEB, GAME):
            for key in ("rpc", "project", "unit", "port"):
                with self.subTest(ref=ref, key=key):
                    with self.assertRaises(UnknownParamError):
                        with built(ref, {**PACKAGE, key: "x"}):
                            pass

    def test_no_param_is_required(self) -> None:
        for ref in (WEB, GAME):
            with self.subTest(ref=ref), built(ref, FLAT):
                pass

    def test_a_name_that_is_not_kebab_or_snake_case_is_refused(self) -> None:
        for ref in (WEB, GAME):
            for name in ("Demo", "demo shop", "1demo", "demo--shop", "-demo"):
                with self.subTest(ref=ref, name=name):
                    with self.assertRaises(InvalidParamError):
                        with built(ref, {"name": name}):
                            pass

    def test_a_parent_needs_a_name(self) -> None:
        for ref in (WEB, GAME):
            with self.subTest(ref=ref):
                with self.assertRaisesRegex(BootstrapError, "needs a `name`"):
                    with built(ref, {"parent": "shop"}):
                        pass


class FormatTestCase(unittest.TestCase):
    def test_the_generated_files_are_valid(self) -> None:
        for ref in (WEB, GAME):
            for params in (FLAT, ONE, PACKAGE, LONG):
                with self.subTest(ref=ref, params=params), built(ref, params) as out:
                    for path in sorted(out.rglob("*.py")):
                        compile(path.read_text(), str(path), "exec")

    def test_the_generated_files_of_usual_names_are_formatted(self) -> None:
        for ref in (WEB, GAME):
            for params in (FLAT, ONE, PACKAGE):
                with self.subTest(ref=ref, params=params), built(ref, params) as out:
                    for path in sorted(out.rglob("*.py")):
                        text = path.read_text()
                        for number, line in enumerate(text.splitlines(), 1):
                            self.assertLessEqual(len(line), 88, f"{path.name}:{number}")
                        if black is not None:
                            formatted = black.format_str(text, mode=black.Mode())
                            self.assertEqual(text, formatted, path.name)
