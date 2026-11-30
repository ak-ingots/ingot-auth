"""A protected operation: an operation as it is, wrapped, proved before it runs."""

__all__ = (
    "AuthProvedParameters",
    "BaseAuthProvedOperation",
)

import abc
import dataclasses
import hashlib
import typing as t

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions
from ingots.puer import create_entity

from ingot_auth.caches import AuthCaller

from .data import AuthProof

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject

    from .guards import BaseAuthProofGuard


class AuthProvedParameters(t.Protocol):
    """
    The parameters of a protected operation: a dataclass, with its proof, if
    any is given, in the field ``proof``; the rest bound to the proof.
    """

    __dataclass_fields__: t.ClassVar[dict[str, t.Any]]

    @property
    def proof(self) -> AuthProof | None: ...


class BaseAuthProvedOperation[ParametersType: AuthProvedParameters, ResultType](
    BaseOperation[ParametersType, ResultType]
):
    """
    A protected operation, a wrapper of an operation as it is, the class of
    its hook :meth:`_get_wrapped_cls`: its guard proves the call, then the
    wrapped runs, created at the place of the wrapper, its parent, its name,
    so that its permissions and its body are those it had. Its parameters
    extend those of the wrapped with ``proof``, the proof bound to the
    session, the operation and the rest::

        @dataclass(frozen=True, slots=True, kw_only=True)
        class ProvedPayParameters(PayParameters):
            proof: AuthProof | None = None

        class ProvedPayOperation(BaseAuthProvedOperation[ProvedPayParameters, str]):
            @t.override
            def _get_wrapped_cls(self) -> type[PayOperation]:
                return PayOperation

    The guard is the project's, ``auth.step_up.default``, unless the
    operation takes another of ``auth.step_up``, an exception declared in a
    slot there, so that every guard of the project is in one place::

        class AppStepUpUnit(AuthStepUpUnit):
            by_password = Slot(AppPasswordGuard)

        class AppProvedDeletePageOperation(ProvedDeletePageOperation):
            project: "AppProject"

            @t.override
            def _get_proof_guard(self) -> BaseAuthProofGuard:
                return self.project.auth.step_up.by_password
    """

    project: "AuthProject"
    _wrapped: BaseOperation[ParametersType, ResultType]

    @t.final
    @t.override
    def _get_permissions(self) -> Permissions:
        return self._get_wrapped().get_permissions()

    @t.final
    @t.override
    async def _run(
        self, parameters: ParametersType, metadata: OperationMetadata
    ) -> ResultType:
        binding = self._get_binding(parameters, metadata)
        await self._get_proof_guard().prove(metadata.caller, binding, parameters.proof)
        return await self._get_wrapped()._run(parameters, metadata)

    @abc.abstractmethod
    def _get_wrapped_cls(self) -> type[BaseOperation[ParametersType, ResultType]]:
        """
        The operation it wraps: one of the parameters it extends, as their
        type is contravariant, and of the same result.
        """
        raise NotImplementedError

    def _get_proof_guard(self) -> "BaseAuthProofGuard":
        return self.project.auth.step_up.default

    @t.final
    def _get_wrapped(self) -> BaseOperation[ParametersType, ResultType]:
        try:
            return self._wrapped
        except AttributeError:
            pass
        self._wrapped = create_entity(self._get_wrapped_cls(), self.parent, self.name)
        return self._wrapped

    @t.final
    def _get_binding(
        self, parameters: ParametersType, metadata: OperationMetadata
    ) -> str:
        # of the parameters, not of the request: the same over any transport
        caller = metadata.caller
        session = caller.session_uid if isinstance(caller, AuthCaller) else caller.uid
        bound = dataclasses.astuple(dataclasses.replace(parameters, proof=None))
        key = repr((session, self.full_name, bound))
        return hashlib.sha256(key.encode()).hexdigest()
