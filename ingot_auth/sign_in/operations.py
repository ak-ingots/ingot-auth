"""The operations of the sign-in."""

__all__ = (
    "AuthAnswerSignInOperation",
    "AuthAnswerSignInParameters",
    "AuthSignInResult",
    "AuthStartSignInOperation",
    "AuthStartSignInParameters",
    "BaseAuthSignInOperation",
)

import typing as t
from dataclasses import dataclass, field

from ingots.defaults.operations import OperationMetadata, Permissions

from ingot_auth.activities import AuthActivityContext
from ingot_auth.methods import (
    AuthMethodDeniedError,
    AuthMethodRefusedError,
    AuthStep,
    AuthStepped,
    AuthVerified,
    BaseAuthFlowOperation,
)
from ingot_auth.storages import (
    AuthActivityAction,
    AuthIdentityNotFoundError,
    AuthSecretNotFoundError,
)

from .data import AuthSignedIn, AuthSignInChallenge

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrPurpose, AuthAttrValue
    from ingot_auth.contexts import BaseAuthContext
    from ingot_auth.methods import BaseAuthMethod

    from . import AuthSignInUnit


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSessionSignedIn(AuthActivityContext):
    """The context of a session opened by a sign-in: its profile, its method."""

    uid: str
    method: str


AuthSignInResult: t.TypeAlias = AuthSignInChallenge | AuthSignedIn


class BaseAuthSignInOperation[ParametersType](
    BaseAuthFlowOperation[ParametersType, AuthSignInResult]
):
    """
    A step of the sign-in: a challenge keeps an attempt for the answer, the
    verified subject ends the sign-in with a session of its profile. A
    sign-in by a method needs its ``CAN_SIGN_IN``, of the caller first, of
    the profile once the method found it. A step replies no sooner than the
    strategy of the timing of the sign-in says, a refusal as late as a
    success.
    """

    FLOW: t.ClassVar[str] = "sign_in"
    parent: "AuthSignInUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_SIGN_IN)

    @t.override
    def _get_method_permissions(
        self, method: "BaseAuthMethod[t.Any, t.Any, t.Any]"
    ) -> Permissions:
        return method.get_sign_in_permissions()

    @t.override
    async def _start_method(
        self,
        method: "BaseAuthMethod[t.Any, t.Any, t.Any]",
        parameters: object,
        metadata: OperationMetadata,
    ) -> AuthStep:
        return await method.start_sign_in(parameters, metadata)

    @t.override
    def _create_challenge(
        self, attempt_uid: str, challenge: object
    ) -> AuthSignInResult:
        return AuthSignInChallenge(attempt_uid=attempt_uid, challenge=challenge)

    @t.override
    def _get_context(self) -> "BaseAuthContext":
        return self.parent.context

    @t.override
    def _publish(self, event: AuthStepped, metadata: OperationMetadata) -> None:
        self.project.events.publish(self.parent.ev_stepped, event, metadata)

    @t.override
    async def _complete(
        self,
        method: "BaseAuthMethod[t.Any, t.Any, t.Any]",
        verified: AuthVerified,
        context: "Mapping[str, AuthAttrValue]",
        metadata: OperationMetadata,
    ) -> tuple[AuthSignInResult, str]:
        """
        Ends the sign-in: finds the profile of the subject, an identifier of
        the kind of the method, checks the profile may sign in by the method,
        by the permissions the access gives it, makes room by the limit of the
        sessions and opens a session, recorded in the activity log in one
        transaction.

        :raises AuthMethodRefusedError: the subject is bound to no profile,
            refused as a wrong secret is, or the secret it was verified by is
            changed meanwhile.
        :raises AuthMethodDeniedError: the profile may not sign in by the
            method.
        :raises AuthSessionsLimitError: the limit of the sessions refuses it.
        """
        auth_unit = self.project.auth
        identities = auth_unit.storage.profiles.identities
        try:
            uid = await identities.find_uid(method.IDENTIFIER_KIND, verified.subject)
        except AuthIdentityNotFoundError:
            raise AuthMethodRefusedError.create() from None
        permissions = await auth_unit.access.permissions.get_permissions(uid)
        if not permissions.has(method.get_sign_in_permissions()):
            raise AuthMethodDeniedError.for_name(method.get_name())
        async with auth_unit.storage.transaction(owner=uid):
            if not await self._is_secret_kept(uid, verified.verified_by):
                raise AuthMethodRefusedError.create()
            closed = await auth_unit.sessions.make_room(uid, metadata)
            await auth_unit.sessions.forget_closed(closed)
            opened = await auth_unit.sessions.open(
                uid, method.get_name(), dict(context)
            )
            await auth_unit.activities.record(
                auth_unit.sessions,
                opened.session_uid,
                AuthActivityAction.SIGN_IN,
                metadata,
                context=AuthSessionSignedIn(uid=uid, method=method.get_name()),
            )
        signed_in = AuthSignedIn(session_uid=opened.session_uid, token=opened.token)
        return signed_in, uid

    @t.final
    async def _is_secret_kept(self, uid: str, secret: str | None) -> bool:
        """
        Whether the secret of a profile is still the one a sign-in was verified
        by; a sign-in verified by none has nothing to check.
        """
        if secret is None:
            return True
        try:
            return await self.project.auth.storage.profiles.secrets.get(uid) == secret
        except AuthSecretNotFoundError:
            return False


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthStartSignInParameters:
    """
    A sign-in starting: the method, what the method starts with, the values
    of the context of the flow, by their names, those of the client, of the
    purposes its user consented to, and those the transport reads, never of
    what the client sends.
    """

    method: str
    parameters: object
    context: "Mapping[str, AuthAttrValue]" = field(default_factory=dict)
    consent: "frozenset[AuthAttrPurpose]" = frozenset()
    transport: "Mapping[str, AuthAttrValue]" = field(default_factory=dict)


class AuthStartSignInOperation(BaseAuthSignInOperation[AuthStartSignInParameters]):
    """
    Starts a sign-in by a method.

    :raises AuthMethodNotFoundError: no method has the name.
    :raises AuthMethodUnsupportedError: the method signs no one in.
    :raises OperationPermissionsError: the caller may not sign in by it.
    :raises AuthMethodRefusedError: the method refuses what it starts with,
        or what it verified is bound to no profile.
    :raises AuthMethodDeniedError: the profile may not sign in by the method.
    """

    @t.override
    async def _run(
        self, parameters: AuthStartSignInParameters, metadata: OperationMetadata
    ) -> AuthSignInResult:
        async with self.project.auth.sign_in.timing.hold():
            return await self.start(
                parameters.method,
                parameters.parameters,
                parameters.context,
                parameters.consent,
                parameters.transport,
                metadata,
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthAnswerSignInParameters:
    """An answer to the challenge of a sign-in, to its attempt."""

    attempt_uid: str
    answer: object = field(repr=False)


class AuthAnswerSignInOperation(BaseAuthSignInOperation[AuthAnswerSignInParameters]):
    """
    Answers the challenge of a sign-in. The attempt is taken by the answer: a
    refused one keeps it until the answers refused reach
    ``AUTH_ATTEMPT_MAX_FAILURES``, then it is over.

    :raises AuthAttemptNotFoundError: no sign-in waits under the id.
    :raises OperationPermissionsError: the caller may not sign in by the
        method of the attempt, closed meanwhile.
    :raises AuthMethodRefusedError: the method refuses the answer, or what it
        verified is bound to no profile.
    :raises AuthMethodDeniedError: the profile may not sign in by the method.
    """

    @t.override
    async def _run(
        self, parameters: AuthAnswerSignInParameters, metadata: OperationMetadata
    ) -> AuthSignInResult:
        async with self.project.auth.sign_in.timing.hold():
            return await self.answer(
                parameters.attempt_uid, parameters.answer, metadata
            )
