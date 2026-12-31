"""The auth over HTTP: the RPCs of the contract, transcoded to JSON."""

import re
import subprocess
import sys
import typing as t
import unittest
from unittest import mock

from ingot_starlette import StarletteProject
from ingot_starlette.contrib.protobuf import get_http_status
from ingot_starlette.logging import StarletteLoggingUnit
from ingot_starlette.runner import StarletteRunner
from ingot_starlette.settings import StarletteSettingsUnit
from ingot_starlette.settings.configs import StarletteConfigs
from ingot_starlette.starlette import StarletteApiUnit, StarletteEndpoint, StarletteUnit
from ingots.defaults.cli import ProjectCliArgs
from ingots.puer import Slot, Unit
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.routing import Mount
from starlette.testclient import TestClient, WebSocketDenialResponse

from ingot_auth import AuthProject
from ingot_auth.__main__ import AuthMemoryMailUnit, AuthMemoryUnit
from ingot_auth.api import PROFILE_HASH_KEY
from ingot_auth.contrib.transports.grpcio import AuthGrpcErrorsUnit
from ingot_auth.contrib.transports.grpcio.errors import BaseAuthGrpcErrorPolicy
from ingot_auth.contrib.transports.starlette import (
    AuthStarletteEmailCodeEndpoint,
    AuthStarletteErrorsUnit,
    AuthStarletteMetadataEndpoint,
    AuthStarletteNicknameEndpoint,
    AuthStarletteOwnPinEndpoint,
    AuthStarletteOwnProfileAttrsEndpoint,
    AuthStarletteOwnProfileEndpoint,
    AuthStarletteOwnSessionsEndpoint,
    AuthStarlettePasswordEndpoint,
    AuthStarletteProfileHashMiddleware,
    AuthStarletteSignInEndpoint,
    AuthStarletteSignOutEndpoint,
    AuthStarletteSignUpEndpoint,
    BaseAuthStarletteErrorPolicy,
    StarletteAuthRpcContext,
)
from ingot_auth.logging import AuthLoggingUnit
from ingot_auth.methods import AuthMethodsUnit
from ingot_auth.methods.email_code import AuthEmailCodeConfigs, AuthEmailCodeMethod
from ingot_auth.methods.nickname import AuthNicknameConfigs, AuthNicknameMethod
from ingot_auth.methods.password import AuthPassword, AuthScryptPasswordHasher
from ingot_auth.profiles import AuthProfilesUnit
from ingot_auth.profiles.attrs import AuthDisplayNameAttrUnit
from ingot_auth.settings import AuthConfigs, AuthSettingsUnit
from ingot_auth.step_up import AuthStepUpUnit
from ingot_auth.step_up.pin import AuthPinUnit

if t.TYPE_CHECKING:
    from collections.abc import Iterator

    from starlette.routing import BaseRoute

PASSWORD: t.Final = "a passphrase long enough"


class TstConfigs(
    AuthNicknameConfigs, AuthEmailCodeConfigs, AuthConfigs, StarletteConfigs
):
    pass


class TstSettingsUnit(AuthSettingsUnit, StarletteSettingsUnit):
    configs = Slot(TstConfigs)


class TstLoggingUnit(AuthLoggingUnit, StarletteLoggingUnit):
    project: "TstProject"


class CheapHasher(AuthScryptPasswordHasher):
    SCRYPT_LOG_N = 4


class CheapPassword(AuthPassword):
    hasher_default = Slot(CheapHasher)


class CheapPin(AuthPinUnit):
    hasher = Slot(CheapHasher)


class TstMethodsUnit(AuthMethodsUnit):
    nickname = Slot(AuthNicknameMethod)
    email_code = Slot(AuthEmailCodeMethod)
    password = Slot(CheapPassword)


class TstProfilesUnit(AuthProfilesUnit):
    display_name = Slot(AuthDisplayNameAttrUnit)


class TstStepUpUnit(AuthStepUpUnit):
    pin = Slot(CheapPin)


class TstAuthUnit(AuthMemoryUnit):
    profiles = Slot(TstProfilesUnit)
    methods = Slot(TstMethodsUnit)
    step_up = Slot(TstStepUpUnit)


class TstAuthEndpoint(StarletteEndpoint, Unit):
    metadata = Slot(AuthStarletteMetadataEndpoint)
    nickname = Slot(AuthStarletteNicknameEndpoint)
    password = Slot(AuthStarlettePasswordEndpoint)
    email_code = Slot(AuthStarletteEmailCodeEndpoint)
    sign_up = Slot(AuthStarletteSignUpEndpoint)
    sign_in = Slot(AuthStarletteSignInEndpoint)
    sign_out = Slot(AuthStarletteSignOutEndpoint)
    own_sessions = Slot(AuthStarletteOwnSessionsEndpoint)
    own_profile = Slot(AuthStarletteOwnProfileEndpoint)
    own_profile_attrs = Slot(AuthStarletteOwnProfileAttrsEndpoint)
    own_pin = Slot(AuthStarletteOwnPinEndpoint)

    @t.override
    def _iter_routes(self) -> "Iterator[BaseRoute]":
        for endpoint in (
            self.metadata,
            self.nickname,
            self.password,
            self.email_code,
            self.sign_up,
            self.sign_in,
            self.sign_out,
            self.own_sessions,
            self.own_profile,
            self.own_profile_attrs,
            self.own_pin,
        ):
            yield from endpoint.get_routes()


class TstApiUnit(StarletteApiUnit):
    auth = Slot(TstAuthEndpoint)

    @t.override
    def _iter_routes(self) -> "Iterator[BaseRoute]":
        yield Mount("/auth", routes=self.auth.get_routes())

    @t.override
    def _iter_middleware(self) -> "Iterator[Middleware]":
        yield Middleware(AuthStarletteProfileHashMiddleware)


class TstStarletteUnit(StarletteUnit):
    errors = Slot(AuthStarletteErrorsUnit)
    api = Slot(TstApiUnit)


class TstProject(AuthProject, StarletteProject):
    mail = Slot(AuthMemoryMailUnit)
    settings = Slot(TstSettingsUnit)
    logging = Slot(TstLoggingUnit)
    auth = Slot(TstAuthUnit)
    starlette = Slot(TstStarletteUnit)


class StarletteTestCase(unittest.TestCase):
    @t.override
    def setUp(self) -> None:
        # the loggers as assertLogs finds them
        quiet = ProjectCliArgs(
            configs=(("IS_PRINT_CONFIGS", "off"), ("IS_CONFIGURE_LOGGING", "off"))
        )
        self.runner = StarletteRunner(TstProject, cli_args=quiet)
        self.client = self.enterContext(
            TestClient(
                self.runner, client=("10.0.0.1", 5000), raise_server_exceptions=False
            )
        )

    def get(self, path: str, token: str) -> t.Any:
        headers = {"authorization": f"Bearer {token}"}
        return self.client.get(f"/api/auth/v1/{path}", headers=headers)

    def post(self, path: str, body: object, token: str | None = None) -> t.Any:
        """The reply of a call accepted."""
        headers = {"authorization": f"Bearer {token}"} if token else {}
        response = self.client.post(f"/api/auth/v1/{path}", json=body, headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def assert_refused(
        self,
        path: str,
        body: object,
        status: int,
        reason: str,
        metadata: dict[str, str] | None = None,
        token: str | None = None,
    ) -> None:
        headers = {"authorization": f"Bearer {token}"} if token else {}
        response = self.client.post(f"/api/auth/v1/{path}", json=body, headers=headers)
        self.assertEqual(response.headers["content-type"], "application/problem+json")
        problem = response.json()
        self.assertEqual(
            (response.status_code, problem["domain"], problem["reason"]),
            (status, "ingot-auth", reason),
        )
        self.assertEqual(problem["metadata"], metadata or {})

    def sign_in(self, password: str = PASSWORD, **changes: object) -> dict[str, str]:
        credentials = {"nickname": "al", "password": password, **changes}
        reply = self.post("methods/nickname:signIn", credentials)
        signed_in: dict[str, str] = reply["result"]["signed_in"]
        return signed_in

    def sign_up_and_in(self) -> str:
        """The token of a new user, ``al``."""
        credentials = {"nickname": "al", "password": PASSWORD}
        signed_up = self.post("methods/nickname:signUp", credentials)
        self.assertTrue(signed_up["result"]["signed_up"]["uid"])
        return self.sign_in()["token"]

    def read_code(self) -> str:
        """The code of the last mail, once the mail is out."""
        project = t.cast(TstProject, self.runner.project)
        portal = self.client.portal
        assert portal is not None
        portal.call(project.auth.dispatcher.join)
        mailer = project.mail.mailer
        match = re.match(r"Your code is (\d+)\.", mailer.get_sent()[-1].text)
        assert match is not None
        return match[1]

    def test_an_email_signs_up_and_in_by_its_code(self) -> None:
        email = {"email": "al@example.com"}
        for flow, start in (("signUp", "startSignUp"), ("signIn", "startSignIn")):
            with self.subTest(flow):
                started = self.post(f"methods/emailCode:{start}", email)
                challenge = started["result"]["challenge"]
                self.assertEqual(challenge["code"], {"length": 6})
                answer = {"attempt_uid": challenge["attempt_uid"]}
                code = self.read_code()
                self.assert_refused(
                    f"{flow}:answer", {**answer, "code": "x"}, 401, "METHOD_REFUSED"
                )
                answered = self.post(f"{flow}:answer", {**answer, "code": code})
        self.assertTrue(answered["result"]["signed_in"]["token"])

    def test_a_user_lists_and_revokes_its_own_sessions(self) -> None:
        token = self.sign_up_and_in()
        phone, tablet = self.sign_in(), self.sign_in()
        listed = self.get("ownSessions", token).json()["sessions"]
        self.assertEqual(sorted(s["is_current"] for s in listed), [False, False, True])
        self.post(f"ownSessions/{phone['session_uid']}:revoke", {}, token)
        self.assertEqual(self.get("ownSessions", phone["token"]).status_code, 401)
        others = self.post("ownSessions:revokeOthers", {}, token)
        self.assertEqual(others, {"count": 1})
        self.assertEqual(self.get("ownSessions", tablet["token"]).status_code, 401)
        self.assert_refused(
            "ownSessions/nope:revoke",
            {},
            404,
            "OWN_SESSION_NOT_FOUND",
            {"session_uid": "nope"},
            token,
        )

    def test_the_token_is_that_of_the_header_alone(self) -> None:
        token = self.sign_up_and_in()
        url = "/api/auth/v1/ownSessions"
        self.assertEqual(self.get("ownSessions", token).status_code, 200)
        unknown = self.get("ownSessions", "s3cret-unknown")
        self.assertEqual(
            (unknown.status_code, unknown.json()["reason"]), (401, "SESSION_NOT_FOUND")
        )
        self.assertNotIn("s3cret", unknown.text)
        # no token told, or not as one: the caller of the auth, who may not
        for request in (
            {},
            {"headers": {"authorization": f"Basic {token}"}},
            {"headers": {"cookie": f"token={token}; authorization={token}"}},
        ):
            with self.subTest(list(request)):
                refused = TestClient(self.runner).get(url, **request)
                self.assertEqual(
                    (refused.status_code, refused.json()["reason"]),
                    (403, "PERMISSION_DENIED"),
                )
        # one of an address goes to the logs of every proxy
        for name, value in (("token", token), ("authorization", f"Bearer {token}")):
            with self.subTest(name):
                refused = self.client.post(
                    f"{url}:revokeOthers", json={}, params={name: value}
                )
                self.assertEqual(
                    (refused.status_code, refused.json()["reason"]),
                    (403, "PERMISSION_DENIED"),
                )

    def test_the_hash_of_the_profile_is_told_to_its_caller(self) -> None:
        token = self.sign_up_and_in()
        profile = self.get("ownProfile", token)
        self.assertEqual(profile.json()["hash"], profile.headers[PROFILE_HASH_KEY])
        self.assertEqual(profile.headers["content-type"], "application/json")
        self.assertEqual(profile.json()["permissions"]["auth.sessions"], "3")
        bearer = f"Bearer {token}"
        refused = self.client.post(
            "/api/auth/v1/ownSessions/nope:revoke",
            json={},
            headers={"authorization": bearer},
        )
        self.assertEqual(refused.status_code, 404)
        self.assertNotIn(PROFILE_HASH_KEY, refused.headers)
        url = "/api/auth/v1/session:signOut"
        signed_out, again = [
            self.client.post(url, json={}, headers={"authorization": bearer})
            for _ in range(2)
        ]
        self.assertTrue(signed_out.headers[PROFILE_HASH_KEY])
        # the token works no more: a sign-out again signs out of nothing
        self.assertEqual(again.status_code, 200)
        self.assertNotIn(PROFILE_HASH_KEY, again.headers)

    def test_the_context_is_of_the_client_the_ip_of_its_connection(self) -> None:
        self.sign_up_and_in()
        device = {"name": "device", "str_value": "iPhone"}
        locale = {"name": "locale", "str_value": "ru"}
        told_ip = {"name": "ip", "str_value": "6.6.6.6"}
        token = self.sign_in(
            context=[device, locale, told_ip], consent=["ATTR_PURPOSE_FUNCTIONAL"]
        )["token"]
        sessions = self.get("ownSessions", token).json()["sessions"]
        (current,) = [session for session in sessions if session["is_current"]]
        self.assertCountEqual(
            current["context"],
            [device, locale, {"name": "ip", "str_value": "10.0.0.1"}],
        )
        self.assert_refused(
            "methods/nickname:signIn",
            {"nickname": "al", "password": PASSWORD, "context": [device, device]},
            400,
            "ATTR_VALUE_INVALID",
            {"name": "device"},
        )
        nowhere = Request({"type": "http", "headers": [], "client": None})
        values = StarletteAuthRpcContext(nowhere).get_transport_values()
        self.assertEqual(values, {})

    def test_a_user_sets_its_own_attribute(self) -> None:
        token = self.sign_up_and_in()
        value = {"name": "auth.profiles.display_name", "str_value": "Al"}
        self.post("ownProfile/attrs:set", {"value": value}, token)
        self.assertEqual(self.get("ownProfile", token).json()["attr_values"], [value])

    def test_a_user_changes_its_password_by_its_token(self) -> None:
        token = self.sign_up_and_in()
        new = "another passphrase long enough"
        path = "ownPassword:change"
        self.assert_refused(
            path,
            {"old_password": "wrong one!", "new_password": new},
            403,
            "PASSWORD_REFUSED",
            token=token,
        )
        changed = self.post(
            path, {"old_password": PASSWORD, "new_password": new}, token
        )
        self.assertEqual(changed, {"revoked_count": 0})
        self.sign_in(new)

    def test_a_user_sets_changes_and_deletes_its_pin(self) -> None:
        token = self.sign_up_and_in()

        def get_kinds() -> list[str]:
            step_up = self.get("ownProfile", token).json()["step_up"]
            return [kind["name"] for kind in step_up["kinds"]]

        self.post("ownPin:set", {"pin": "2468"}, token)
        self.assertEqual(get_kinds(), ["password", "pin"])
        self.assert_refused(
            "ownPin:delete", {"pin": "0000"}, 403, "PROOF_REFUSED", token=token
        )
        self.post("ownPin:change", {"old_pin": "2468", "new_pin": "1357"}, token)
        self.post("ownPin:delete", {"pin": "1357"}, token)
        self.assertEqual(get_kinds(), ["password"])

    def test_the_metadata_is_open_to_anyone(self) -> None:
        for headers in ({}, {"authorization": "Bearer unknown"}):
            with self.subTest(headers=headers):
                response = self.client.get("/api/auth/v1/metadata", headers=headers)
                self.assertEqual(response.status_code, 200)
                metadata = response.json()
                self.assertEqual(
                    [method["name"] for method in metadata["methods"]],
                    ["nickname", "email_code"],
                )
                self.assertIn(
                    {"name": "pin", "pin": {"min_length": 4, "max_length": 8}},
                    metadata["step_up"]["kinds"],
                )
                self.assertNotIn(PROFILE_HASH_KEY, response.headers)

    def test_a_nickname_of_nobody_is_refused_as_a_wrong_password(self) -> None:
        self.sign_up_and_in()
        wrong, nobody = [
            self.client.post("/api/auth/v1/methods/nickname:signIn", json=credentials)
            for credentials in (
                {"nickname": "al", "password": "wrong one!"},
                {"nickname": "nobody", "password": PASSWORD},
            )
        ]
        self.assertEqual(
            (wrong.status_code, wrong.json()["reason"]), (401, "METHOD_REFUSED")
        )
        self.assertEqual(
            (nobody.status_code, nobody.json()), (wrong.status_code, wrong.json())
        )
        self.assertNotIn("set-cookie", wrong.headers)

    def test_a_field_not_of_its_type_never_reaches_the_storage(self) -> None:
        self.sign_up_and_in()
        for body in (
            {"nick": "al"},
            # an operator of MongoDB in the place of a text
            {"nickname": {"$ne": ""}, "password": PASSWORD},
            {"nickname": "al", "password": {"$gt": ""}},
        ):
            with self.subTest(body=body):
                refused = self.client.post(
                    "/api/auth/v1/methods/nickname:signIn", json=body
                )
                self.assertEqual(refused.status_code, 400)

    def test_a_fault_of_the_storage_tells_the_client_nothing(self) -> None:
        token = self.sign_up_and_in()
        project = t.cast(TstProject, self.runner.project)
        fault = OSError("mongodb://user:s3cret@host")
        sessions = type(project.auth.storage.sessions)
        with (
            mock.patch.object(sessions, "_get_open", side_effect=fault),
            self.assertLogs(level="ERROR"),
        ):
            failed = self.get("ownSessions", token)
        self.assertEqual(failed.status_code, 500)
        self.assertNotIn("s3cret", failed.text)

    def test_no_log_tells_a_token_a_password_or_a_pin(self) -> None:
        with self.assertLogs(level="DEBUG") as logs:
            token = self.sign_up_and_in()
            self.get("ownProfile", "s3cret-unknown")
            self.post("ownPin:set", {"pin": "86421"}, token)
            self.assert_refused(
                "ownPin:delete", {"pin": "97531"}, 403, "PROOF_REFUSED", token=token
            )
        told = "\n".join(logs.output)
        self.assertIn("ownPin:delete: AuthProofRefusedError", told)
        for secret in (token, "s3cret-unknown", PASSWORD):
            self.assertNotIn(secret, told)
        for pin in ("86421", "97531"):
            # not a part of a longer number: a log may tell the address of an object
            self.assertNotRegex(told, rf"(?<!\d){pin}(?!\d)")

    def test_a_websocket_passes_the_middleware_to_the_refusal_of_the_api(self) -> None:
        with self.assertRaises(WebSocketDenialResponse) as caught:
            with self.client.websocket_connect("/api/auth/v1/metadata"):
                pass  # pragma: no cover
        self.assertEqual(caught.exception.status_code, 404)


class ErrorsTestCase(unittest.TestCase):
    def test_both_transports_tell_the_same_statuses(self) -> None:
        # those of gRPC are told one by one by its tests
        grpc, http = [
            {
                name: slot.cls
                for name, slot in errors.slots_iter()
                if name.startswith("auth_")
            }
            for errors in (AuthGrpcErrorsUnit, AuthStarletteErrorsUnit)
        ]
        self.assertEqual(list(grpc), list(http))
        for name, policy in grpc.items():
            with self.subTest(name):
                self.assertEqual(
                    (http[name].EXCEPTION, http[name].REASON, http[name].STATUS),
                    (
                        policy.EXCEPTION,
                        policy.REASON,
                        get_http_status(policy.CODE.value[0]),
                    ),
                )

    def test_a_base_of_no_code_takes_none(self) -> None:
        class AppGrpcErrorPolicy(BaseAuthGrpcErrorPolicy):
            pass

        class AppStarletteErrorPolicy(BaseAuthStarletteErrorPolicy):
            pass

        self.assertFalse(hasattr(AppGrpcErrorPolicy, "CODE"))
        self.assertFalse(hasattr(AppStarletteErrorPolicy, "STATUS"))

    def test_it_needs_no_grpcio(self) -> None:
        # a process of its own: this one has imported grpc already
        code = (
            "import sys, ingot_auth.contrib.transports.starlette; "
            "print(sorted({'grpc', 'ingot_grpcio'} & set(sys.modules)))"
        )
        command = [sys.executable, "-c", code]
        done = subprocess.run(
            command, capture_output=True, text=True, check=True, timeout=60
        )
        self.assertEqual(done.stdout.strip(), "[]")
