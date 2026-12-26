import typing as t
import unittest
from unittest import mock

from ingots.defaults.settings.configs import BoolConfig
from ingots.puer import Slot

from ingot_auth.__main__ import AuthMemoryProject, AuthMemoryUnit
from ingot_auth.metadata import AuthMetadata, AuthStepUpMetadata
from ingot_auth.methods import AuthMethodsUnit, BaseAuthMethod
from ingot_auth.methods.email_code import (
    AuthEmailCodeConfigs,
    AuthEmailCodeMethod,
)
from ingot_auth.methods.nickname import (
    AuthNicknameConfigs,
    AuthNicknameMethod,
)
from ingot_auth.policies import AuthLengthConfig
from ingot_auth.settings import AuthConfigs, AuthSettingsUnit
from ingot_auth.step_up import AuthPasswordProof, AuthStepUpUnit
from ingot_auth.step_up.pin import AuthPinProof, AuthPinUnit

from tests import OperationsMixin


class NoFlowMethod(BaseAuthMethod[str, str, None]):
    pass


class TstMethodsUnit(AuthMethodsUnit):
    nickname = Slot(AuthNicknameMethod)
    email_code = Slot(AuthEmailCodeMethod)
    no_flow = Slot(NoFlowMethod)


class TstStepUpUnit(AuthStepUpUnit):
    pin = Slot(AuthPinUnit)


class TstAuthUnit(AuthMemoryUnit):
    methods = Slot(TstMethodsUnit)
    step_up = Slot(TstStepUpUnit)


class TstConfigs(AuthNicknameConfigs, AuthEmailCodeConfigs, AuthConfigs):
    AUTH_SIGN_UP_NICKNAME_ENABLED = BoolConfig(False)  # by invitation only


class TstSettingsUnit(AuthSettingsUnit):
    configs = Slot(TstConfigs)


class TstProject(AuthMemoryProject):
    settings = Slot(TstSettingsUnit)
    auth = Slot(TstAuthUnit)


class MetadataTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))

    async def get(self, project: AuthMemoryProject) -> AuthMetadata:
        self.project = project
        told: AuthMetadata = await self.run_operation(
            project.auth.metadata.op_get, None
        )
        return told

    async def test_the_methods_are_those_of_the_slots_with_their_flows(self) -> None:
        for values, flows in (
            (
                {},
                [
                    ("nickname", False, True),
                    ("email_code", True, True),
                    ("no_flow", False, False),
                ],
            ),
            # a flow closed is closed for every method
            (
                {"AUTH_SIGN_UP_ENABLED": False},
                [
                    ("nickname", False, True),
                    ("email_code", False, True),
                    ("no_flow", False, False),
                ],
            ),
        ):
            with self.subTest(values=values):
                project = TstProject()
                project.settings.configs.apply(values)
                metadata = await self.get(project)
                self.assertEqual(
                    [(m.name, m.sign_up, m.sign_in) for m in metadata.methods], flows
                )

    async def test_the_step_up_and_the_contexts_are_told(self) -> None:
        metadata = await self.get(TstProject())
        self.assertEqual(
            metadata.step_up,
            AuthStepUpMetadata(
                kinds=(AuthPasswordProof, AuthPinProof),
                pin_lengths=AuthLengthConfig(min=4, max=8),
            ),
        )
        self.assertEqual(
            [
                (context.name, [attr.name for attr in context.attrs])
                for context in metadata.contexts
            ],
            [
                (name, [f"{name}.device", f"{name}.locale"])
                for name in ("auth.sign_up.context", "auth.sign_in.context")
            ],
        )

    async def test_an_auth_of_no_method_tells_its_password_alone(self) -> None:
        metadata = await self.get(AuthMemoryProject())
        self.assertEqual(metadata.methods, ())
        self.assertEqual(
            metadata.step_up, AuthStepUpMetadata(kinds=(AuthPasswordProof,))
        )
