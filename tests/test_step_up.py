"""The step-up: a protected operation proved by its guard before it runs."""

import dataclasses
import typing as t
import unittest
from unittest import mock

from ingots.defaults.operations import (
    BaseOperation,
    Caller,
    OperationMetadata,
    Permissions,
)
from ingots.puer import Factory, Slot, Unit

from ingot_auth.caches import AuthCaller
from ingot_auth.step_up import (
    AuthPasswordProof,
    BaseAuthProofVerifier,
    AuthEveryCallGuard,
    AuthProof,
    AuthProofNotConfiguredError,
    AuthProofRefusedError,
    AuthProofRequiredError,
    AuthStepUpUnit,
    BaseAuthProofGuard,
    BaseAuthProvedOperation,
)
from tests import ANONYMOUS, ROOT
from tests.test_password import TstAuthUnit, TstProject

PASSWORD: t.Final = "correct horse battery staple"
RIGHT: t.Final = AuthPasswordProof(password=PASSWORD)
WRONG: t.Final = AuthPasswordProof(password="another horse battery staple")


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class CodeProof(AuthProof):
    """A kind of the tests, beside the password: a code, its binding seen."""

    code: str = dataclasses.field(repr=False)


class CodeVerifier(BaseAuthProofVerifier[CodeProof]):
    """Every caller has it, the code ``42`` right; the bindings it was given."""

    def __init__(self) -> None:
        self.bindings: list[str] = []

    @t.override
    def get_proof_type(self) -> type[CodeProof]:
        return CodeProof

    @t.override
    async def is_configured(self, caller: Caller) -> bool:
        return isinstance(caller, AuthCaller)

    @t.override
    async def verify(self, caller: Caller, proof: CodeProof, binding: str) -> None:
        self.bindings.append(binding)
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

    strict = Slot(AuthEveryCallGuard)
    by_password = Slot(PasswordGuard)
    by_code = Slot(CodeGuard)


class StrictPayOperation(ProvedPayOperation):
    """Proved every call, whatever the project."""

    project: "StepUpProject"

    @t.override
    def _get_proof_guard(self) -> BaseAuthProofGuard:
        return self.project.auth.step_up.strict


class PasswordPayOperation(ProvedPayOperation):
    project: "StepUpProject"

    @t.override
    def _get_proof_guard(self) -> BaseAuthProofGuard:
        return self.project.auth.step_up.by_password


class ShopUnit(Unit):
    op_pay = Factory(ProvedPayOperation)


class StrictShopUnit(ShopUnit):
    op_pay = Factory(StrictPayOperation)


class PasswordShopUnit(ShopUnit):
    op_pay = Factory(PasswordPayOperation)


class CodePayOperation(ProvedPayOperation):
    project: "StepUpProject"

    @t.override
    def _get_proof_guard(self) -> BaseAuthProofGuard:
        return self.project.auth.step_up.by_code


class CodeShopUnit(ShopUnit):
    op_pay = Factory(CodePayOperation)


class OpenAuthUnit(TstAuthUnit):
    step_up = Slot(TstStepUpUnit)


class StepUpProject(TstProject):
    """No proof set: the default of the auth, nothing asked."""

    auth = Slot(OpenAuthUnit)
    shop = Slot(ShopUnit)
    strict = Slot(StrictShopUnit)
    by_password = Slot(PasswordShopUnit)
    by_code = Slot(CodeShopUnit)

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


class StepUpFixture(unittest.IsolatedAsyncioTestCase):
    """A project, alice with a password, bob with none, and a payment."""

    project: StepUpProject

    async def set_up(self, project: StepUpProject) -> None:
        self.enterContext(mock.patch("ingots.defaults.operations.runner.logger"))
        self.project = project
        auth = project.auth
        password = await auth.methods.password.hash(PASSWORD)
        await auth.storage.profiles.secrets.put("a1", password)
        self.alice = await self.sign_in("a1")
        self.bob = await self.sign_in("b1")  # no password

    async def sign_in(self, profile_uid: str) -> AuthCaller:
        session = await self.project.auth.sessions.open(profile_uid, "nickname", {})
        caller = await self.project.auth.sessions.authenticate(session.token)
        assert isinstance(caller, AuthCaller)
        return caller

    async def pay(
        self,
        caller: Caller,
        proof: AuthProof | None = None,
        order_uid: str = "o1",
        shop: ShopUnit | None = None,
    ) -> t.Any:
        operations = self.project.operations
        shop = shop or self.project.shop
        return await operations.run(
            shop.op_pay,
            ProvedPayParameters(order_uid=order_uid, proof=proof),
            operations.create_metadata(caller),
        )


class EveryCallTestCase(StepUpFixture):
    """A project proving every call, by the password or a code."""

    project: EveryCallProject

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        await self.set_up(EveryCallProject())

    async def test_a_right_proof_runs_the_operation_wrapped(self) -> None:
        self.assertEqual(await self.pay(self.alice, RIGHT), "paid o1")
        # at the place of the wrapper, its permissions and its name its own
        self.assertEqual(self.project.paid_at, ["shop.op_pay"])

    async def test_nothing_runs_unproved(self) -> None:
        with self.assertRaises(AuthProofRequiredError):
            await self.pay(self.alice)
        self.assertEqual(self.project.paid_at, [])

    async def test_no_proof_is_required_with_the_kinds_of_the_guard(self) -> None:
        with self.assertRaises(AuthProofRequiredError) as caught:
            await self.pay(self.alice)
        self.assertEqual(caught.exception.accepted, (AuthPasswordProof, CodeProof))
        self.assertEqual(
            str(caught.exception), "a proof is required: AuthPasswordProof, CodeProof"
        )

    async def test_the_kinds_required_are_not_of_the_caller(self) -> None:
        # what the caller has set up is the client's to know, by the profile
        with self.assertRaises(AuthProofRequiredError) as caught:
            await self.pay(self.bob)
        self.assertEqual(caught.exception.accepted, (AuthPasswordProof, CodeProof))

    async def test_a_proof_of_a_kind_not_set_up_is_refused_as_such(self) -> None:
        with self.assertRaises(AuthProofNotConfiguredError) as caught:
            await self.pay(self.bob, RIGHT)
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

    async def test_a_wrong_proof_is_refused(self) -> None:
        with self.assertRaises(AuthProofRefusedError):
            await self.pay(self.alice, WRONG)
        with self.assertRaises(AuthProofRefusedError):
            await self.pay(self.alice, CodeProof(code="7"))

    async def test_a_caller_with_no_profile_has_none_set_up(self) -> None:
        with self.assertRaises(AuthProofNotConfiguredError):
            await self.pay(ANONYMOUS, RIGHT)

    async def test_root_and_the_system_prove_nothing(self) -> None:
        system = self.project.operations.callers.get_auth_system()
        self.assertEqual(await self.pay(ROOT), "paid o1")
        self.assertEqual(await self.pay(system), "paid o1")

    async def test_the_binding_is_of_the_session_and_the_parameters(self) -> None:
        code = CodeProof(code="42")
        await self.pay(self.alice, code)
        await self.pay(self.alice, code)
        await self.pay(self.alice, code, order_uid="o2")
        await self.pay(await self.sign_in("a1"), code)
        await self.pay(self.alice, code, shop=self.project.strict)
        first, again, other, session, strict = self.project.auth.step_up.code.bindings
        self.assertEqual(first, again)
        self.assertEqual(len({first, other, session, strict}), 4)

    async def test_a_guard_of_a_unit_narrows_the_kinds(self) -> None:
        shop = self.project.by_password
        with self.assertRaises(AuthProofRequiredError) as caught:
            await self.pay(self.alice, CodeProof(code="42"), shop=shop)
        self.assertEqual(caught.exception.accepted, (AuthPasswordProof,))
        self.assertEqual(await self.pay(self.alice, RIGHT, shop=shop), "paid o1")
        with self.assertRaises(AuthProofNotConfiguredError) as not_set_up:
            await self.pay(self.bob, AuthPasswordProof(password="x"), shop=shop)
        self.assertIs(not_set_up.exception.kind, AuthPasswordProof)

    async def test_the_project_tells_the_kinds_it_accepts(self) -> None:
        step_up = self.project.auth.step_up
        self.assertEqual(tuple(step_up.get_verifiers()), (AuthPasswordProof, CodeProof))
        self.assertIs(step_up.get_verifier(CodeProof), step_up.code)


class OpenTestCase(StepUpFixture):
    """A project that sets no proof: nothing asked but by a unit's own guard."""

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        await self.set_up(StepUpProject())

    async def test_nothing_is_asked(self) -> None:
        self.assertEqual(await self.pay(self.alice), "paid o1")
        self.assertEqual(await self.pay(ANONYMOUS, WRONG), "paid o1")

    async def test_a_unit_proves_otherwise_by_its_guard(self) -> None:
        with self.assertRaises(AuthProofRequiredError) as caught:
            await self.pay(self.alice, shop=self.project.strict)
        self.assertEqual(caught.exception.accepted, (AuthPasswordProof,))
        self.assertEqual(
            await self.pay(self.alice, RIGHT, shop=self.project.strict), "paid o1"
        )

    async def test_a_kind_of_a_guard_the_project_has_not_is_required(self) -> None:
        self.assertIsNone(self.project.auth.step_up.get_verifier(CodeProof))
        with self.assertRaises(AuthProofRequiredError) as caught:
            await self.pay(self.alice, CodeProof(code="42"), shop=self.project.by_code)
        self.assertEqual(caught.exception.accepted, (CodeProof,))

    async def test_the_project_tells_its_kinds_all_the_same(self) -> None:
        step_up = self.project.auth.step_up
        self.assertEqual(tuple(step_up.get_verifiers()), (AuthPasswordProof,))
