"""The step-up: a protected operation proved by its guard before it runs."""

import dataclasses
import typing as t
import unittest

from ingots.defaults.operations import (
    ANONYMOUS,
    BaseOperation,
    Caller,
    OperationMetadata,
    Permissions,
)
from ingots.puer import Factory, Slot, Unit

from ingot_auth.callers import AuthCaller
from ingot_auth.step_up import (
    AuthEveryCallGuard,
    AuthPasswordProof,
    AuthProof,
    AuthProofNotConfiguredError,
    AuthProofRefusedError,
    AuthProofRequiredError,
    AuthStepUpUnit,
    BaseAuthProofGuard,
    BaseAuthProofVerifier,
    BaseAuthProvedOperation,
)

from tests import ROOT, OperationsMixin
from tests.methods.test_password import TstAuthUnit, TstProject

PASSWORD: t.Final = "correct horse battery staple"
RIGHT: t.Final = AuthPasswordProof(password=PASSWORD)
ANOTHER: t.Final = AuthPasswordProof(password="another horse battery staple")


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class CodeProof(AuthProof):
    """A kind of the tests, beside the password: a code."""

    code: str = dataclasses.field(repr=False)


class CodeVerifier(BaseAuthProofVerifier[CodeProof]):
    """Every caller has it, the code ``42`` right."""

    @t.override
    def get_proof_type(self) -> type[CodeProof]:
        return CodeProof

    @t.override
    async def is_configured(self, profile_uid: str) -> bool:
        return True

    @t.override
    async def verify(self, caller: Caller, proof: CodeProof) -> None:
        if proof.code != "42":
            raise AuthProofRefusedError.for_kind(CodeProof)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class PayParameters:
    order_uid: str


class PayOperation(BaseOperation[PayParameters, str]):
    """An operation as it is, which knows no proof; where it ran, seen."""

    project: "StepUpProject"

    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(self, parameters: PayParameters, metadata: OperationMetadata) -> str:
        self.project.paid_at.append(self.full_name)
        return f"paid {parameters.order_uid}"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ProvedPayParameters(PayParameters):
    proof: AuthProof | None = None


class ProvedPayOperation(BaseAuthProvedOperation[ProvedPayParameters, str]):
    @t.override
    def _get_wrapped_cls(self) -> type[BaseOperation[ProvedPayParameters, str]]:
        return PayOperation


class PasswordGuard(AuthEveryCallGuard):
    """The password alone, whatever else the project accepts."""

    @t.override
    def _get_proof_types(self) -> tuple[type[AuthProof], ...]:
        return (AuthPasswordProof,)


class CodeGuard(AuthEveryCallGuard):
    """A code alone, which a project may not have."""

    @t.override
    def _get_proof_types(self) -> tuple[type[AuthProof], ...]:
        return (CodeProof,)


class TstStepUpUnit(AuthStepUpUnit):
    """The exceptions of the project, guards of their own beside the default."""

    by_password = Slot(PasswordGuard)
    by_code = Slot(CodeGuard)


class PasswordPayOperation(ProvedPayOperation):
    project: "StepUpProject"

    @t.override
    def _get_proof_guard(self) -> BaseAuthProofGuard:
        return self.project.auth.step_up.by_password


class CodePayOperation(ProvedPayOperation):
    project: "StepUpProject"

    @t.override
    def _get_proof_guard(self) -> BaseAuthProofGuard:
        return self.project.auth.step_up.by_code


class ShopUnit(Unit):
    op_pay = Factory(ProvedPayOperation)
    op_pay_by_password = Factory(PasswordPayOperation)
    op_pay_by_code = Factory(CodePayOperation)


class OpenAuthUnit(TstAuthUnit):
    step_up = Slot(TstStepUpUnit)


class StepUpProject(TstProject):
    """No proof set: the default of the auth, nothing asked."""

    auth = Slot(OpenAuthUnit)
    shop = Slot(ShopUnit)

    def __init__(self) -> None:
        super().__init__()
        self.paid_at: list[str] = []


class EveryCallStepUpUnit(TstStepUpUnit):
    default = Slot(AuthEveryCallGuard)
    code = Slot(CodeVerifier)


class EveryCallAuthUnit(OpenAuthUnit):
    step_up = Slot(EveryCallStepUpUnit)


class EveryCallProject(StepUpProject):
    auth = Slot(EveryCallAuthUnit)


class StepUpFixture(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    """a1 and c1, each with a password of its own, b1 with none, and a payment."""

    project: StepUpProject

    async def set_up(self, project: StepUpProject) -> None:
        self.project = project
        auth_unit = project.auth
        for uid, proof in (("a1", RIGHT), ("c1", ANOTHER)):
            secret = await auth_unit.methods.password.hash(proof.password)
            await auth_unit.storage.profiles.secrets.put(uid, secret)
        self.alice = await self.sign_in("a1")
        self.bob = await self.sign_in("b1")

    async def sign_in(self, profile_uid: str) -> AuthCaller:
        session = await self.project.auth.sessions.open(profile_uid, "nickname")
        return await self.project.auth.sessions.authenticate(session.token)

    async def pay(
        self, caller: Caller, proof: AuthProof | None = None, factory: t.Any = None
    ) -> t.Any:
        parameters = ProvedPayParameters(order_uid="o1", proof=proof)
        return await self.run_operation(
            factory or self.project.shop.op_pay, parameters, caller
        )


class EveryCallTestCase(StepUpFixture):
    """A project proving every call, by the password or a code."""

    project: EveryCallProject

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        await self.set_up(EveryCallProject())

    async def test_a_right_proof_runs_the_operation_wrapped(self) -> None:
        full_width = AuthPasswordProof(password="ｃｏｒｒｅｃｔ" + PASSWORD[7:])
        for proof in (RIGHT, full_width, CodeProof(code="42")):
            self.assertEqual(await self.pay(self.alice, proof), "paid o1")
        # at the place of the wrapper, its permissions and its name its own
        self.assertEqual(self.project.paid_at, ["shop.op_pay"] * 3)

    async def test_nothing_runs_unproved_the_kinds_accepted_told(self) -> None:
        # to bob too: what a caller has set up, its profile tells
        for caller in (self.alice, self.bob, ANONYMOUS):
            with self.subTest(caller=caller.uid):
                with self.assertRaises(AuthProofRequiredError) as caught:
                    await self.pay(caller)
                self.assertEqual(
                    caught.exception.accepted, (AuthPasswordProof, CodeProof)
                )
        self.assertEqual(
            str(caught.exception), "a proof is required: AuthPasswordProof, CodeProof"
        )
        self.assertEqual(self.project.paid_at, [])

    async def test_a_wrong_proof_is_refused(self) -> None:
        # another: the right password of c1, given by a1
        for proof in (
            ANOTHER,
            AuthPasswordProof(password=""),
            AuthPasswordProof(password="x" * 1025),
            CodeProof(code="7"),
        ):
            with self.subTest(kind=type(proof)):
                with self.assertRaises(AuthProofRefusedError):
                    await self.pay(self.alice, proof)
        self.assertEqual(self.project.paid_at, [])

    async def test_a_proof_of_a_kind_not_set_up_is_refused_as_such(self) -> None:
        # of no profile: anonymous, and the caller of a call bearing no token
        for caller in (self.bob, ANONYMOUS, self.project.auth.get_caller()):
            with self.subTest(caller=caller.uid):
                with self.assertRaises(AuthProofNotConfiguredError) as caught:
                    await self.pay(caller, RIGHT)
                self.assertIs(caught.exception.kind, AuthPasswordProof)
        self.assertEqual(
            str(caught.exception), "the proof is not set up: AuthPasswordProof"
        )

    async def test_a_subclass_of_a_kind_is_not_that_kind(self) -> None:
        @dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
        class OtherProof(AuthPasswordProof):
            pass

        with self.assertRaises(AuthProofRequiredError):
            await self.pay(self.alice, OtherProof(password=PASSWORD))

    async def test_root_proves_nothing(self) -> None:
        self.assertEqual(await self.pay(ROOT), "paid o1")

    async def test_a_guard_of_an_operation_narrows_the_kinds(self) -> None:
        by_password = self.project.shop.op_pay_by_password
        with self.assertRaises(AuthProofRequiredError) as caught:
            await self.pay(self.alice, CodeProof(code="42"), by_password)
        self.assertEqual(caught.exception.accepted, (AuthPasswordProof,))
        self.assertEqual(await self.pay(self.alice, RIGHT, by_password), "paid o1")

    async def test_the_project_tells_the_kinds_it_accepts(self) -> None:
        step_up_unit = self.project.auth.step_up
        self.assertEqual(
            tuple(step_up_unit.get_verifiers()), (AuthPasswordProof, CodeProof)
        )
        self.assertIs(step_up_unit.get_verifier(CodeProof), step_up_unit.code)

    async def test_no_proof_goes_into_the_logs(self) -> None:
        with self.assertLogs("ingots.defaults.operations", "DEBUG") as logs:
            await self.pay(self.alice, RIGHT)
        shown = "\n".join(logs.output)
        self.assertIn("ProvedPayParameters(", shown)
        self.assertNotIn(PASSWORD, shown)


class OpenTestCase(StepUpFixture):
    """A project that sets no proof: nothing asked but by a guard of an operation."""

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        await self.set_up(StepUpProject())

    async def test_nothing_is_asked(self) -> None:
        self.assertEqual(await self.pay(self.alice), "paid o1")
        self.assertEqual(await self.pay(ANONYMOUS, ANOTHER), "paid o1")

    async def test_an_operation_is_proved_by_its_own_guard(self) -> None:
        by_password = self.project.shop.op_pay_by_password
        with self.assertRaises(AuthProofRequiredError):
            await self.pay(self.alice, factory=by_password)
        self.assertEqual(await self.pay(self.alice, RIGHT, by_password), "paid o1")

    async def test_a_kind_of_a_guard_the_project_has_not_is_required(self) -> None:
        self.assertEqual(
            tuple(self.project.auth.step_up.get_verifiers()), (AuthPasswordProof,)
        )
        with self.assertRaises(AuthProofRequiredError) as caught:
            await self.pay(
                self.alice, CodeProof(code="42"), self.project.shop.op_pay_by_code
            )
        self.assertEqual(caught.exception.accepted, (CodeProof,))
