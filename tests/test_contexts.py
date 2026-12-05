import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions
from ingots.puer import Factories, Slot

from ingot_auth.__main__ import (
    AuthMemoryProject,
    AuthMemorySignInUnit,
    AuthMemoryUnit,
)
from ingot_auth.attrs import AuthAttrPurpose, AuthAttrValue
from ingot_auth.contexts import (
    AuthContextInvalidError,
    BaseAuthContextAttrUnit,
    BaseAuthDerivedAttrUnit,
    BaseAuthRequiredAttrUnit,
)
from ingot_auth.methods import (
    AuthFlowStep,
    AuthMethodRefusedError,
    AuthMethodsUnit,
    AuthStepped,
)
from ingot_auth.sign_in import (
    AuthSignedIn,
    AuthStartSignInParameters,
)
from ingot_auth.sign_up import (
    AuthAnswerSignUpParameters,
    AuthSignUpChallenge,
    AuthSignUpContext,
    AuthSignUpUnit,
    AuthStartSignUpParameters,
)
from ingot_auth.testing.methods import AuthTestingMethod, AuthTestingStart

from tests import get_session

STEPS: list[AuthStepped] = []
CLIENT: t.Final[dict[str, AuthAttrValue]] = {
    "device": "iPhone",
    "locale": "ru",
    "invite": "BOB-FRIEND",
    "utm_source": "facebook",
}
TRANSPORT: t.Final[dict[str, AuthAttrValue]] = {"ip": "10.0.0.1"}
EVERY: t.Final = frozenset(AuthAttrPurpose)


class InviteAttrUnit(BaseAuthContextAttrUnit[str]):
    """The code of a friend's invite: a service the user asked for."""

    PURPOSE = AuthAttrPurpose.NECESSARY

    @t.override
    def _check(self, value: str) -> bool:
        return 4 <= len(value) <= 16 and value.isupper()


class UtmSourceAttrUnit(BaseAuthContextAttrUnit[str]):
    PURPOSE = AuthAttrPurpose.MARKETING


class ClientAttrUnit(BaseAuthRequiredAttrUnit[str]):
    """The name of the client, the application, which it must give."""


class CountryAttrUnit(BaseAuthDerivedAttrUnit[str]):
    """The country of the IP, of a database of the deployment."""

    PURPOSE = AuthAttrPurpose.ANALYTICS

    parent: "AppSignUpContext"

    @t.override
    def _derive(self, values: t.Mapping[str, AuthAttrValue]) -> str | None:
        return {"10.0.0.1": "BY"}.get(self.parent.ip.get(values) or "")


class AppSignUpContext(AuthSignUpContext):
    invite = Slot(InviteAttrUnit)
    utm_source = Slot(UtmSourceAttrUnit)
    country = Slot(CountryAttrUnit)


class StepsSeen(BaseOperation[AuthStepped, None]):
    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(self, parameters: AuthStepped, metadata: OperationMetadata) -> None:
        STEPS.append(parameters)


class AppSignUpUnit(AuthSignUpUnit):
    context = Slot(AppSignUpContext)
    ev_stepped = Factories[BaseOperation[AuthStepped, None]](StepsSeen)


class AppSignInUnit(AuthMemorySignInUnit):
    ev_stepped = Factories[BaseOperation[AuthStepped, None]](StepsSeen)


class AppMethodsUnit(AuthMethodsUnit):
    testing = Slot(AuthTestingMethod)


class AppAuthUnit(AuthMemoryUnit):
    methods = Slot(AppMethodsUnit)
    sign_up = Slot(AppSignUpUnit)
    sign_in = Slot(AppSignInUnit)


class AppProject(AuthMemoryProject):
    auth = Slot(AppAuthUnit)


class ContextsTestCase(unittest.TestCase):
    @t.override
    def setUp(self) -> None:
        self.project = AppProject()
        self.context = self.project.auth.sign_up.context

    def test_a_context_describes_what_the_client_gives(self) -> None:
        self.assertEqual(
            [(info.name, info.purpose) for info in self.context.describe()],
            [
                ("auth.sign_up.context.device", AuthAttrPurpose.NECESSARY),
                ("auth.sign_up.context.locale", AuthAttrPurpose.FUNCTIONAL),
                ("auth.sign_up.context.invite", AuthAttrPurpose.NECESSARY),
                ("auth.sign_up.context.utm_source", AuthAttrPurpose.MARKETING),
            ],
        )

    def test_the_values_are_taken_by_their_sources_and_read_typed(self) -> None:
        values = self.context.take(
            {**CLIENT, "ip": "6.6.6.6", "unknown": 1}, EVERY, TRANSPORT
        )
        self.assertEqual(
            values,
            {**CLIENT, "ip": "10.0.0.1", "country": "BY"},
        )
        self.assertEqual(self.context.invite.get(values), "BOB-FRIEND")
        self.assertEqual(
            self.context.select(values, AuthAttrPurpose.ANALYTICS),
            {"country": "BY"},
        )

    def test_no_consent_drops_all_but_the_necessary(self) -> None:
        values = self.context.take(CLIENT, frozenset(), TRANSPORT)
        self.assertEqual(
            values, {"device": "iPhone", "invite": "BOB-FRIEND", "ip": "10.0.0.1"}
        )

    def test_an_invalid_request_is_refused_every_attribute_named(self) -> None:
        with self.assertRaises(AuthContextInvalidError) as error:
            self.context.take({"device": 7, "invite": "lower"}, EVERY, {})
        self.assertEqual(
            (error.exception.place, error.exception.refused),
            ("auth.sign_up.context", ("device: kind", "invite: check")),
        )
        self.assertIn("device: kind", str(error.exception))

    def test_a_required_attribute_is_missing_or_read_as_given(self) -> None:
        class ClientContext(AppSignUpContext):
            client = Slot(ClientAttrUnit)

        class ClientSignUpUnit(AppSignUpUnit):
            context = Slot(ClientContext)

        class ClientAuthUnit(AppAuthUnit):
            sign_up = Slot(ClientSignUpUnit)

        class ClientProject(AuthMemoryProject):
            auth = Slot(ClientAuthUnit)

        project = ClientProject()
        context = project.auth.sign_up.context
        with self.assertRaises(AuthContextInvalidError) as error:
            context.take({}, EVERY, {})
        self.assertEqual(error.exception.refused, ("client: missing",))
        values = context.take({"client": "web"}, EVERY, {})
        self.assertEqual(context.client.get(values), "web")


class FlowsTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        STEPS.clear()
        self.project = AppProject()
        self.metadata = self.project.operations.create_metadata(
            caller=self.project.auth.get_caller()
        )

    async def run_operation(self, factory: t.Any, parameters: t.Any) -> t.Any:
        runner = self.project.operations.runner
        return await runner.run(factory, parameters, self.metadata)

    async def test_the_context_goes_with_the_flows_and_their_steps(self) -> None:
        auth = self.project.auth
        challenge = await self.run_operation(
            auth.sign_up.op_start,
            AuthStartSignUpParameters(
                method="testing",
                parameters=AuthTestingStart(subject="a@b.c", code="1"),
                context=CLIENT,
                consent=EVERY,
                transport=TRANSPORT,
            ),
        )
        assert isinstance(challenge, AuthSignUpChallenge)
        with self.assertRaises(AuthMethodRefusedError):
            await self.run_operation(
                auth.sign_up.op_answer,
                AuthAnswerSignUpParameters(
                    attempt_uid=challenge.attempt_uid, answer="2"
                ),
            )
        signed_up = await self.run_operation(
            auth.sign_up.op_answer,
            AuthAnswerSignUpParameters(attempt_uid=challenge.attempt_uid, answer="1"),
        )
        taken = {**CLIENT, **TRANSPORT, "country": "BY"}
        record = await auth.storage.sign_up.records.get(signed_up.uid)
        self.assertEqual(record.context, taken)
        await self.project.events.join()
        self.assertEqual(
            [(s.step, s.attempt_uid, s.profile_uid, s.refused) for s in STEPS],
            [
                (AuthFlowStep.START, challenge.attempt_uid, None, None),
                (
                    AuthFlowStep.ANSWER,
                    challenge.attempt_uid,
                    None,
                    "AuthMethodRefusedError",
                ),
                (AuthFlowStep.ANSWER, None, signed_up.uid, None),
            ],
        )
        self.assertEqual({(s.flow, s.method) for s in STEPS}, {("sign_up", "testing")})
        self.assertTrue(all(s.context == taken for s in STEPS))
        # the sign-in: its session keeps its context
        signed_in = await self.run_operation(
            auth.sign_in.op_start,
            AuthStartSignInParameters(
                method="testing",
                parameters=AuthTestingStart(subject="a@b.c"),
                context={"device": "laptop"},
                transport=TRANSPORT,
            ),
        )
        assert isinstance(signed_in, AuthSignedIn)
        session = await get_session(self.project, signed_in.session_uid)
        self.assertEqual(session.context, {"device": "laptop", "ip": "10.0.0.1"})
        await self.project.events.join()
        self.assertEqual(
            (STEPS[-1].flow, STEPS[-1].profile_uid), ("sign_in", signed_up.uid)
        )

    async def test_a_start_refused_is_told_with_its_context(self) -> None:
        auth = self.project.auth
        for subject in ("a@b.c", "a@b.c"):
            try:
                await self.run_operation(
                    auth.sign_up.op_start,
                    AuthStartSignUpParameters(
                        method="testing",
                        parameters=AuthTestingStart(subject=subject),
                        context={"device": "iPhone"},
                    ),
                )
            except Exception as error:
                refused = type(error).__name__
        await self.project.events.join()
        self.assertEqual(
            (STEPS[-1].step, STEPS[-1].refused, STEPS[-1].context),
            (AuthFlowStep.START, refused, {"device": "iPhone"}),
        )
        with self.assertRaises(AuthContextInvalidError):
            await self.run_operation(
                auth.sign_up.op_start,
                AuthStartSignUpParameters(
                    method="testing",
                    parameters=AuthTestingStart(subject="x"),
                    context={"device": ""},
                ),
            )
