"""The operations of the sign-up."""

__all__ = (
    "AuthAnswerSignUpOperation",
    "AuthAnswerSignUpParameters",
    "AuthSignUpResult",
    "AuthStartSignUpOperation",
    "AuthStartSignUpParameters",
    "BaseAuthSignUpOperation",
)

import os
import typing as t
from dataclasses import dataclass, field

from ingots.defaults.operations import OperationMetadata, Permissions

from ingot_auth.activities import AuthActivityContext
from ingot_auth.methods import (
    AuthStep,
    AuthStepped,
    AuthVerified,
    BaseAuthFlowOperation,
)
from ingot_auth.storages import (
    AuthActivityAction,
    AuthIdentity,
    AuthProfile,
    AuthSignUpRecord,
)

from .data import AuthSignedUp, AuthSignUpChallenge

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrPurpose, AuthAttrValue
    from ingot_auth.contexts import BaseAuthContext
    from ingot_auth.methods import BaseAuthMethod

    from . import AuthSignUpUnit


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthProfileSignedUp(AuthActivityContext):
    """The context of a profile created by a sign-up in the activity log."""

    method: str
    identifier_kind: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthIdentityBound(AuthActivityContext):
    """The context of an identifier bound to a profile: its kind, never its value."""

    kind: str


AuthSignUpResult: t.TypeAlias = AuthSignUpChallenge | AuthSignedUp


class BaseAuthSignUpOperation[ParametersType](
    BaseAuthFlowOperation[ParametersType, AuthSignUpResult]
):
    """
    A step of the sign-up: a challenge keeps an attempt for the answer, the
    verified subject ends the sign-up with a profile bound to it. A sign-up
    by a method needs its ``CAN_SIGN_UP``. The uid of a new profile comes
    from :meth:`_create_uid`, the time from :meth:`_get_now`.
    """

    FLOW: t.ClassVar[str] = "sign_up"
    parent: "AuthSignUpUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_SIGN_UP)

    @t.override
    def _get_method_permissions(
        self, method: "BaseAuthMethod[t.Any, t.Any, t.Any]"
    ) -> Permissions:
        return method.get_sign_up_permissions()

    @t.override
    async def _start_method(
        self,
        method: "BaseAuthMethod[t.Any, t.Any, t.Any]",
        parameters: object,
        metadata: OperationMetadata,
    ) -> AuthStep:
        return await method.start_sign_up(parameters, metadata)

    @t.override
    def _create_challenge(
        self, attempt_uid: str, challenge: object
    ) -> AuthSignUpResult:
        return AuthSignUpChallenge(attempt_uid=attempt_uid, challenge=challenge)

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
    ) -> tuple[AuthSignUpResult, str]:
        """
        Ends the sign-up, in one transaction of the storage: binds the
        subject, an identifier of the kind of the method, to a new profile,
        keeps the secret of the profile if the method gave one, creates the
        profile and keeps the record, the profile created and the identifier
        bound recorded in the activity log. The binding goes first, so of two
        sign-ups of one identifier, by one method or two of its kind, only one
        goes on.

        :raises AuthIdentityConflictError: the identifier is bound already.
        """
        storage = self.project.auth.storage
        uid = self._create_uid()
        now = self._get_now()
        identity = AuthIdentity(
            kind=method.IDENTIFIER_KIND, value=verified.subject, profile_uid=uid
        )
        record = AuthSignUpRecord(
            uid=uid,
            method=method.get_name(),
            signed_up_at=now,
            context=dict(context),
        )
        # an identity, global, with the data of its owner: a debt (ADR 0021)
        async for transaction in storage.transactions(owner=uid):
            async with transaction:
                await storage.profiles.identities.create(identity)
                if verified.secret is not None:
                    await storage.profiles.secrets.put(uid, verified.secret)
                await storage.profiles.create(AuthProfile(uid=uid, created_at=now))
                await storage.sign_up.records.add(record)
                activities = self.project.auth.activities
                profiles = self.project.auth.profiles
                await activities.record(
                    profiles,
                    uid,
                    AuthActivityAction.CREATE,
                    metadata,
                    context=AuthProfileSignedUp(
                        method=method.get_name(), identifier_kind=method.IDENTIFIER_KIND
                    ),
                )
                await activities.record(
                    profiles,
                    uid,
                    AuthActivityAction.BIND,
                    metadata,
                    context=AuthIdentityBound(kind=method.IDENTIFIER_KIND),
                )
        return AuthSignedUp(uid=uid), uid

    def _create_uid(self) -> str:
        """
        The uid of a new profile: random, telling nothing of the user; 128 bits,
        32 hexadecimal digits, as the uids of the runs of ingots.
        """
        return os.urandom(16).hex()


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthStartSignUpParameters:
    """
    A sign-up starting: the method, what the method starts with, the values
    of the context of the flow, by their names, those of the client, of the
    purposes its user consented to, and those the transport reads, never of
    what the client sends.
    """

    method: str
    parameters: object
    context: "Mapping[str, AuthAttrValue]" = field(default_factory=dict)
    consent: "frozenset[AuthAttrPurpose]" = frozenset()
    transport: "Mapping[str, AuthAttrValue]" = field(default_factory=dict)


class AuthStartSignUpOperation(BaseAuthSignUpOperation[AuthStartSignUpParameters]):
    """
    Starts a sign-up by a method.

    :raises AuthMethodNotFoundError: no method has the name.
    :raises AuthMethodUnsupportedError: the method signs no one up.
    :raises OperationPermissionsError: the caller may not sign up by it.
    :raises AuthMethodInvalidError: it breaks a policy of the method.
    :raises AuthMethodRefusedError: the method refuses what it starts with.
    :raises AuthIdentityConflictError: the subject is bound already.
    """

    @t.override
    async def _run(
        self, parameters: AuthStartSignUpParameters, metadata: OperationMetadata
    ) -> AuthSignUpResult:
        return await self.start(
            parameters.method,
            parameters.parameters,
            parameters.context,
            parameters.consent,
            parameters.transport,
            metadata,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthAnswerSignUpParameters:
    """An answer to the challenge of a sign-up, to its attempt."""

    attempt_uid: str
    answer: object = field(repr=False)


class AuthAnswerSignUpOperation(BaseAuthSignUpOperation[AuthAnswerSignUpParameters]):
    """
    Answers the challenge of a sign-up. The attempt is taken by the answer: a
    refused one keeps it until the answers refused reach
    ``AUTH_ATTEMPT_MAX_FAILURES``, then it is over.

    :raises AuthAttemptNotFoundError: no sign-up waits under the id.
    :raises OperationPermissionsError: the caller may not sign up by the
        method of the attempt, closed meanwhile.
    :raises AuthMethodRefusedError: the method refuses the answer.
    :raises AuthIdentityConflictError: the subject is bound already.
    """

    @t.override
    async def _run(
        self, parameters: AuthAnswerSignUpParameters, metadata: OperationMetadata
    ) -> AuthSignUpResult:
        return await self.answer(parameters.attempt_uid, parameters.answer, metadata)
