"""The base of the operations of the flows the methods run in."""

__all__ = ("BaseAuthFlowOperation",)

import abc
import dataclasses
import datetime
import typing as t

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions
from ingots.puer import UserError

from ingot_auth.caches import AuthAttempt, AuthAttemptNotFoundError
from ingot_auth.tokens import build_token

from .base import BaseAuthMethod
from .errors import AuthMethodRefusedError
from .events import AuthFlowStep, AuthStepped
from .steps import AuthChallenge, AuthStep, AuthVerified

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrPurpose, AuthAttrValue
    from ingot_auth.contexts import BaseAuthContext
    from ingot_auth.project import AuthProject


class BaseAuthFlowOperation[ParametersType, ResultType](
    BaseOperation[ParametersType, ResultType]
):
    """
    A step of a flow, a sign-up, a sign-in, by any method: :meth:`start`
    runs the start of the method, :meth:`answer` an answer to its challenge,
    and :meth:`proceed` goes on from the step the method gives, a challenge
    keeping an attempt of the flow, :attr:`FLOW`, for the answer, the subject
    verified ending the flow by :meth:`_complete`. The start takes the
    context of the flow, of its hook :meth:`_get_context`, from the values
    of the request, kept by the attempt to the end; each step done or
    refused is the event :class:`AuthStepped`, published by its hook
    :meth:`_publish_stepped`.

    The runner checks the caller may run the flow, the step that it may by
    the method, as the runner cannot: one operation serves every method. A
    flow tells what of a method it needs and runs, its hooks.
    """

    # the flow of the attempts this one keeps and takes: sign_up, sign_in
    FLOW: t.ClassVar[str]

    project: "AuthProject"

    @t.final
    async def get_method(
        self, name: str, metadata: OperationMetadata
    ) -> BaseAuthMethod[t.Any, t.Any, t.Any]:
        """
        The method of a name, which the caller may run the flow by: it has
        the flag of the flow of the method, which its toggle gives, checked
        by the checker of the operations as the runner checks any.

        :raises AuthMethodNotFoundError: no method has the name.
        :raises AuthMethodUnsupportedError: the method takes no such flow.
        :raises OperationPermissionsError: the caller may not run it by it.
        """
        method_unit = self.project.auth.methods.get(name)
        await self.project.operations.checker.check(
            type(self), self._get_method_permissions(method_unit), metadata
        )
        return method_unit

    @t.final
    async def start(
        self,
        name: str,
        parameters: object,
        client: "Mapping[str, AuthAttrValue]",
        consent: "frozenset[AuthAttrPurpose]",
        transport: "Mapping[str, AuthAttrValue]",
        metadata: OperationMetadata,
    ) -> ResultType:
        """
        Starts the flow by a method, with the values of the request, of the
        client, those of the purposes of its ``consent``, and of the
        transport, taken by the context of the flow.

        :raises AuthMethodNotFoundError: no method has the name.
        :raises AuthMethodUnsupportedError: the method takes no such flow.
        :raises OperationPermissionsError: the caller may not run it by it.
        :raises AuthContextInvalidError: the values refused by the context.
        :raises AuthMethodInvalidError: it breaks policies of the method.
        :raises AuthMethodRefusedError: the method refuses what it starts with.
        """
        method_unit = await self.get_method(name, metadata)
        context = self._get_context().take(client, consent, transport)
        flow_step = AuthFlowStep.START
        try:
            step = await self._start_method(method_unit, parameters, metadata)
            return await self.proceed(method_unit, step, context, flow_step, metadata)
        except UserError as error:
            self._publish_refused(method_unit, flow_step, context, error, metadata)
            raise

    @t.final
    async def answer(
        self, attempt_uid: str, answer: object, metadata: OperationMetadata
    ) -> ResultType:
        """
        Answers the challenge of an attempt of the flow. The attempt is taken
        by the answer: a refused one keeps it until the answers refused reach
        ``AUTH_ATTEMPT_MAX_FAILURES``, then it is over.

        :raises AuthAttemptNotFoundError: no attempt of the flow has the id.
        :raises OperationPermissionsError: the caller may not run the flow by
            the method of the attempt, closed meanwhile.
        :raises AuthMethodRefusedError: the method refuses the answer.
        """
        attempts = self.project.auth.cache.attempts
        attempt = await attempts.take(attempt_uid)
        if attempt.flow != self.FLOW:
            raise AuthAttemptNotFoundError.create()
        method_unit = await self.get_method(attempt.method, metadata)
        context = attempt.context
        flow_step = AuthFlowStep.ANSWER
        try:
            try:
                step = await method_unit.answer(attempt.state, answer)
            except AuthMethodRefusedError:
                failures = attempt.failures + 1
                configs = self.project.settings.configs
                if failures < configs.AUTH_ATTEMPT_MAX_FAILURES:
                    await attempts.put(dataclasses.replace(attempt, failures=failures))
                raise
            return await self.proceed(
                method_unit, step, context, flow_step, metadata, attempt.failures
            )
        except UserError as error:
            self._publish_refused(
                method_unit, flow_step, context, error, metadata, attempt.uid
            )
            raise

    @t.final
    async def proceed(
        self,
        method: BaseAuthMethod[t.Any, t.Any, t.Any],
        step: AuthStep,
        context: "Mapping[str, AuthAttrValue]",
        flow_step: AuthFlowStep,
        metadata: OperationMetadata,
        failures: int = 0,
    ) -> ResultType:
        """
        Goes on after a step of the method: to its challenge, kept by an
        attempt with the values of the context, or to the end; the step
        done published.
        """
        if isinstance(step, AuthChallenge):
            attempt = AuthAttempt(
                uid=build_token(self.project.settings.configs.AUTH_REGION),
                flow=self.FLOW,
                method=method.get_name(),
                state=step.state,
                context=context,
                expires_at=self._get_now() + self._get_attempt_ttl(),
                failures=failures,
            )
            await self.project.auth.cache.attempts.put(attempt)
            self._publish(
                AuthStepped(
                    flow=self.FLOW,
                    method=method.get_name(),
                    step=flow_step,
                    context=context,
                    attempt_uid=attempt.uid,
                ),
                metadata,
            )
            return self._create_challenge(attempt.uid, step.challenge)
        result, profile_uid = await self._complete(method, step, context, metadata)
        self._publish(
            AuthStepped(
                flow=self.FLOW,
                method=method.get_name(),
                step=flow_step,
                context=context,
                profile_uid=profile_uid,
            ),
            metadata,
        )
        return result

    @abc.abstractmethod
    def _get_method_permissions(
        self, method: BaseAuthMethod[t.Any, t.Any, t.Any]
    ) -> Permissions:
        """
        What the caller needs to run the flow by a method, its flag of it.

        :raises AuthMethodUnsupportedError: the method takes no such flow.
        """
        raise NotImplementedError(f"{type(self).__qualname__}._get_method_permissions")

    @abc.abstractmethod
    async def _start_method(
        self,
        method: BaseAuthMethod[t.Any, t.Any, t.Any],
        parameters: object,
        metadata: OperationMetadata,
    ) -> AuthStep:
        """The start of the flow of a method, on what the client starts with."""
        raise NotImplementedError(f"{type(self).__qualname__}._start_method")

    @abc.abstractmethod
    def _create_challenge(self, attempt_uid: str, challenge: object) -> ResultType:
        """The result of a challenge of the method, kept by an attempt."""
        raise NotImplementedError(f"{type(self).__qualname__}._create_challenge")

    @abc.abstractmethod
    async def _complete(
        self,
        method: BaseAuthMethod[t.Any, t.Any, t.Any],
        verified: AuthVerified,
        context: "Mapping[str, AuthAttrValue]",
        metadata: OperationMetadata,
    ) -> tuple[ResultType, str]:
        """
        Ends the flow on the subject a method verified, recorded in the log:
        its result and the uid of its profile.
        """
        raise NotImplementedError(f"{type(self).__qualname__}._complete")

    @abc.abstractmethod
    def _get_context(self) -> "BaseAuthContext":
        """The context of the flow, of the slot of its unit."""
        raise NotImplementedError(f"{type(self).__qualname__}._get_context")

    @abc.abstractmethod
    def _publish(self, event: AuthStepped, metadata: OperationMetadata) -> None:
        """Publishes a step to the listeners of the flow, of its unit."""
        raise NotImplementedError(f"{type(self).__qualname__}._publish")

    @t.final
    def _publish_refused(
        self,
        method: BaseAuthMethod[t.Any, t.Any, t.Any],
        flow_step: AuthFlowStep,
        context: "Mapping[str, AuthAttrValue]",
        error: UserError,
        metadata: OperationMetadata,
        attempt_uid: str | None = None,
    ) -> None:
        self._publish(
            AuthStepped(
                flow=self.FLOW,
                method=method.get_name(),
                step=flow_step,
                context=context,
                attempt_uid=attempt_uid,
                refused=type(error).__name__,
            ),
            metadata,
        )

    def _get_now(self) -> datetime.datetime:
        return datetime.datetime.now(datetime.UTC)

    def _get_attempt_ttl(self) -> datetime.timedelta:
        configs = self.project.settings.configs
        return datetime.timedelta(seconds=configs.AUTH_ATTEMPT_TTL)
