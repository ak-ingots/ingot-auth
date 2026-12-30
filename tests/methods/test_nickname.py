"""The method of a nickname and a password, and the policies of both."""

import typing as t
import unittest
from unicodedata import normalize
from unittest import mock

from ingots.defaults.operations import (
    BaseOperation,
    OperationMetadata,
    OperationPermissionsError,
    Permissions,
)
from ingots.puer import Slot

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.methods import (
    AuthMethodInvalidError,
    AuthMethodRefusedError,
)
from ingot_auth.methods.nickname import (
    AuthNicknameConfigs,
    AuthNicknameMethod,
    AuthNicknameSignUpPolicies,
    AuthNicknameStart,
)
from ingot_auth.methods.password import (
    AuthHasIdentifiers,
    AuthPasswordSetPolicies,
)
from ingot_auth.policies import (
    AuthChars,
    AuthCharsConfig,
    AuthCharsPolicy,
    AuthHasValue,
    AuthLengthConfig,
    AuthLengthPolicy,
    AuthPolicyViolationError,
)
from ingot_auth.settings import AuthConfigs, AuthSettingsUnit
from ingot_auth.sign_in import AuthSignedIn, AuthStartSignInParameters
from ingot_auth.sign_up import AuthSignedUp, AuthStartSignUpParameters
from ingot_auth.storages import AuthIdentity

from tests import OperationsMixin
from tests.methods.test_password import TstAuthUnit, TstMethodsUnit, TstPassword

PASSWORD: t.Final = "correct horse battery staple"


class NicknameMethodsUnit(TstMethodsUnit):
    nickname = Slot(AuthNicknameMethod)


class NicknameAuthUnit(TstAuthUnit):
    methods = Slot(NicknameMethodsUnit)


class TstConfigs(AuthNicknameConfigs, AuthConfigs):
    pass


class TstSettingsUnit(AuthSettingsUnit):
    configs = Slot(TstConfigs)


class NicknameProject(AuthMemoryProject):
    settings = Slot(TstSettingsUnit)
    auth = Slot(NicknameAuthUnit)


class NicknameChars(AuthCharsPolicy):
    CONFIG = AuthCharsConfig(allowed=AuthChars.LETTERS | AuthChars.DIGITS)


class HasPasswordAndIdentifiers(AuthHasValue, AuthHasIdentifiers, t.Protocol):
    pass


class NoIdentifierPolicy(BaseOperation[HasPasswordAndIdentifiers, None]):
    """A policy of an application, of a part the parameters of a password give."""

    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(
        self, parameters: HasPasswordAndIdentifiers, metadata: OperationMetadata
    ) -> None:
        if any(i in parameters.value for i in parameters.identifiers):
            raise AuthPolicyViolationError.for_policy("identifier")


class PasswordLength(AuthLengthPolicy):
    CONFIG = AuthLengthConfig(min=8)


class PolicedNicknameMethod(AuthNicknameMethod):
    policies_sign_up_nickname = AuthNicknameSignUpPolicies(NicknameChars)


class PolicedPassword(TstPassword):
    policies_set = AuthPasswordSetPolicies(PasswordLength, NoIdentifierPolicy)


class PolicedMethodsUnit(NicknameMethodsUnit):
    nickname = Slot(PolicedNicknameMethod)
    password = Slot(PolicedPassword)


class PolicedAuthUnit(NicknameAuthUnit):
    methods = Slot(PolicedMethodsUnit)


class PolicedProject(NicknameProject):
    auth = Slot(PolicedAuthUnit)


class NicknameFixture(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    project: NicknameProject

    async def sign_up(self, nickname: str, password: str = PASSWORD) -> str:
        start = AuthNicknameStart(nickname=nickname, password=password)
        auth_unit = self.project.auth
        result = await self.run_operation(
            auth_unit.sign_up.op_start,
            AuthStartSignUpParameters(method="nickname", parameters=start),
            auth_unit.get_caller(),
        )
        assert isinstance(result, AuthSignedUp)
        return result.uid

    async def sign_in(self, nickname: str, password: str = PASSWORD) -> str:
        """Signs in, giving the uid of the profile."""
        start = AuthNicknameStart(nickname=nickname, password=password)
        auth_unit = self.project.auth
        result = await self.run_operation(
            auth_unit.sign_in.op_start,
            AuthStartSignInParameters(method="nickname", parameters=start),
            auth_unit.get_caller(),
        )
        assert isinstance(result, AuthSignedIn)
        return (await auth_unit.sessions.authenticate(result.token)).uid


class NicknameMethodTestCase(NicknameFixture):
    @t.override
    def setUp(self) -> None:
        self.project = NicknameProject()

    async def test_a_nickname_signs_in_with_its_password_however_typed(self) -> None:
        uid = await self.sign_up("Ａlice", "ｃｏｒｒｅｃｔ horse battery staple")
        for nickname, password in (
            ("alice", PASSWORD),
            ("ALICE", PASSWORD),
            ("Ａｌｉｃｅ", "ｃｏｒｒｅｃｔ horse battery staple"),
        ):
            with self.subTest(nickname=nickname):
                self.assertEqual(await self.sign_in(nickname, password), uid)
        identities = self.project.auth.storage.profiles.identities
        self.assertEqual(await identities.find_uid("nickname", "alice"), uid)

    async def test_the_password_is_of_the_profile_kept_as_its_hash(self) -> None:
        uid = await self.sign_up("alice")
        profiles_unit = self.project.auth.storage.profiles
        secret = await profiles_unit.secrets.get(uid)
        self.assertTrue(secret.startswith("$scrypt$ln=4,r=8,p=1$"), secret)
        await profiles_unit.identities.create(
            AuthIdentity(kind="nickname", value="wonder", profile_uid=uid)
        )
        self.assertEqual(await self.sign_in("wonder"), uid)

    async def test_a_wrong_password_and_an_unknown_nickname_are_refused_alike(
        self,
    ) -> None:
        await self.sign_up("alice")
        await self.sign_up("carol", "another horse battery staple")
        refusals = []
        for nickname in ("alice", "bob"):
            with mock.patch.object(
                TstPassword, "_verify", autospec=True, side_effect=TstPassword._verify
            ) as verify:
                with self.assertRaises(AuthMethodRefusedError) as error:
                    await self.sign_in(nickname, "another horse battery staple")
            # as many hashes verified, so the time tells nothing either
            refusals.append((repr(error.exception), verify.call_count))
        self.assertEqual(refusals[0], refusals[1])

    async def test_no_secret_goes_into_the_logs(self) -> None:
        with self.assertLogs("ingots.defaults.operations", "DEBUG") as logs:
            await self.sign_up("alice")
            await self.sign_in("alice")
            with self.assertRaises(AuthMethodRefusedError):
                await self.sign_in("alice", "a wrong horse")
        shown = "\n".join(logs.output)
        self.assertIn("AuthNicknameStart(nickname='alice')", shown)
        self.assertIn("AuthSignedIn(session_uid=", shown)
        (kept,) = await self.project.auth.storage.sessions.get_all_open(None, 9)
        for secret in (PASSWORD, "a wrong horse", "token=", kept.token_hash):
            self.assertNotIn(secret, shown)

    async def test_a_flow_closed_by_its_toggle_is_refused(self) -> None:
        for flow in ("SIGN_UP", "SIGN_IN"):
            with self.subTest(flow=flow):
                self.project = NicknameProject()
                self.project.settings.configs.apply(
                    {f"AUTH_{flow}_NICKNAME_ENABLED": False}
                )
                is_signing_up = flow == "SIGN_UP"
                method_unit = self.project.auth.methods.nickname
                self.assertEqual(
                    (
                        method_unit.get_sign_up_enabled(),
                        method_unit.get_sign_in_enabled(),
                    ),
                    (not is_signing_up, is_signing_up),
                )
                if not is_signing_up:
                    await self.sign_up("alice")
                refused = self.sign_up if is_signing_up else self.sign_in
                with self.assertRaises(OperationPermissionsError):
                    await refused("alice")


class PoliciesTestCase(NicknameFixture):
    @t.override
    def setUp(self) -> None:
        self.project = PolicedProject()

    async def assert_refused(
        self, nickname: str, password: str, field: str, *policies: str
    ) -> None:
        with self.assertRaises(AuthMethodInvalidError) as error:
            await self.sign_up(nickname, password)
        self.assertEqual(
            (error.exception.field, error.exception.policies), (field, policies)
        )

    async def test_the_core_asks_the_length_of_owasp_of_a_password_alone(
        self,
    ) -> None:
        self.project = NicknameProject()
        for nickname, password in (
            ("", "x" * 15),
            ("al ice", "x" * 128),
            ("x" * 100, "ｘ" * 15),  # characters of its NFKC, not bytes
        ):
            await self.sign_up(nickname, password)
        for length in (0, 14, 129):
            with self.subTest(length=length):
                await self.assert_refused("bob", "x" * length, "password", "length")

    async def test_a_value_too_long_is_refused_before_it_is_normalized(self) -> None:
        # one character of 18 of its NFKC
        self.project = NicknameProject()
        for flow in (self.sign_up, self.sign_in):
            for nickname, password, field in (
                ("\ufdfa" * 101, PASSWORD, "nickname"),
                ("alice", "\ufdfa" * 1025, "password"),
            ):
                with (
                    self.subTest(flow=flow.__name__, field=field),
                    mock.patch("unicodedata.normalize", wraps=normalize) as normalized,
                    self.assertRaises(AuthMethodInvalidError) as error,
                ):
                    await flow(nickname, password)
                self.assertEqual(
                    (error.exception.field, error.exception.policies),
                    (field, ("length",)),
                )
                given = [call.args[1] for call in normalized.call_args_list]
                self.assertNotIn(nickname if field == "nickname" else password, given)

    async def test_a_value_of_the_longest_signs_in(self) -> None:
        self.project = NicknameProject()
        uid = await self.sign_up("x" * 100)
        self.assertEqual(await self.sign_in("X" * 100), uid)
        with self.assertRaises(AuthMethodRefusedError):
            await self.sign_in("x" * 100, "x" * 1024)

    async def test_a_sign_up_keeps_the_policies_of_the_application(self) -> None:
        await self.assert_refused("al ice", PASSWORD, "nickname", "chars")
        await self.assert_refused("alice", "short", "password", "length")
        await self.assert_refused(
            "Alice", "alice-in-wonderland", "password", "identifier"
        )
        await self.assert_refused("alice", "alice", "password", "length", "identifier")
        # eight characters once normalized, the ligature of two
        await self.sign_up("Ａlice", "\ufb01ve-six")

    async def test_the_violations_a_policy_nests_are_told_in_their_order(
        self,
    ) -> None:
        nested = ExceptionGroup(
            "rules", [AuthPolicyViolationError.for_policy(name) for name in ("a", "b")]
        )
        with mock.patch.object(PasswordLength, "_run", side_effect=nested):
            await self.assert_refused(
                "alice", "alice", "password", "a", "b", "identifier"
            )

    async def test_a_policy_failing_otherwise_fails_the_sign_up_as_it_is(
        self,
    ) -> None:
        # no other error warns: the runner logs the failure
        with mock.patch.object(PasswordLength, "_run", side_effect=OSError("down")):
            with self.assertRaises(ExceptionGroup) as error:
                await self.sign_up("alice")
        self.assertIsInstance(error.exception.exceptions[0], OSError)
