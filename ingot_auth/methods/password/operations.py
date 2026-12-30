"""
The operations of the password: its change by its user, the event of it, and
the mail telling it, the subscriber the core declares.
"""

__all__ = (
    "AuthChangeOwnPasswordOperation",
    "AuthChangeOwnPasswordParameters",
    "AuthChangeOwnPasswordResult",
    "AuthMailPasswordChangedOperation",
    "AuthPasswordChanged",
)

import asyncio
import datetime
import logging
import typing as t
from dataclasses import dataclass, field

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions

from ingot_auth.callers import get_signed_in
from ingot_auth.storages import (
    AuthActivityAction,
    AuthSecretChangedError,
    AuthSecretNotFoundError,
)

from .errors import AuthPasswordRefusedError
from .policies import AuthPasswordSetParameters

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject

    from . import AuthPassword

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthPasswordChanged:
    """The password of a profile was changed, in a session."""

    profile_uid: str
    session_uid: str
    changed_at: datetime.datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthChangeOwnPasswordParameters:
    """The old password and the new one: neither in its ``repr``."""

    old: str = field(repr=False)
    new: str = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthChangeOwnPasswordResult:
    """How many other sessions of the profile the change closed."""

    revoked: int


class AuthChangeOwnPasswordOperation(
    BaseOperation[AuthChangeOwnPasswordParameters, AuthChangeOwnPasswordResult]
):
    """
    Changes the password of the caller, in its session, the old one given:
    the old verified, the new checked by ``policies_change`` and written on
    the condition that the hash read is still there; the other sessions of
    the profile closed, ``REVOKED`` by the user, and the change recorded,
    all in one transaction. Then its event, ``ev_changed``: the user told.

    :raises AuthNotSignedInError: the caller has no session, the root.
    :raises AuthPasswordRefusedError: the old password is not that of the
        profile, it has none, or the password was changed meanwhile.
    :raises AuthMethodInvalidError: the new one breaks policies, or either
        is too long.
    """

    project: "AuthProject"
    parent: "AuthPassword"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_CHANGE_OWN)

    @t.override
    async def _run(
        self, parameters: AuthChangeOwnPasswordParameters, metadata: OperationMetadata
    ) -> AuthChangeOwnPasswordResult:
        caller = get_signed_in(metadata)
        password_unit, auth_unit = self.parent, self.project.auth
        storage_unit = auth_unit.storage
        try:
            secret = await storage_unit.profiles.secrets.get(caller.uid)
        except AuthSecretNotFoundError:
            secret = None
        old = await password_unit.normalize(parameters.old, metadata)
        if not await password_unit._verify_secret(old, secret):
            raise AuthPasswordRefusedError.create()
        assert secret is not None
        new = await password_unit.normalize(parameters.new, metadata)
        identities = await storage_unit.profiles.identities.get_of(caller.uid)
        await password_unit._check(
            password_unit.policies_change,
            AuthPasswordSetParameters(
                value=new,
                identifiers=tuple(identity.value for identity in identities),
            ),
            metadata,
        )
        hashed = await password_unit.hash(new)
        sessions_unit = auth_unit.sessions
        try:
            async with storage_unit.transaction(owner=caller.uid):
                await storage_unit.profiles.secrets.replace(caller.uid, secret, hashed)
                await auth_unit.activities.record(
                    password_unit, caller.uid, AuthActivityAction.UPDATE, metadata
                )
                revoked = await sessions_unit.revoke(
                    caller.uid, metadata, kept=caller.session_uid
                )
        except AuthSecretChangedError:
            raise AuthPasswordRefusedError.create() from None
        event = AuthPasswordChanged(
            profile_uid=caller.uid,
            session_uid=caller.session_uid,
            changed_at=sessions_unit._get_now(),
        )
        self.project.events.publish(password_unit.ev_changed, event, metadata)
        return AuthChangeOwnPasswordResult(revoked=revoked)


class AuthMailPasswordChangedOperation(BaseOperation[AuthPasswordChanged, None]):
    """
    The subscriber of the change of a password the core declares: a mail to
    every email bound to the profile, by the mailer of the project, built by
    :meth:`AuthPassword._build_changed_mail`; a profile with no email gets
    none, logged. The identities of the kinds of :attr:`IDENTIFIER_KINDS`
    are the emails.
    """

    IDENTIFIER_KINDS: t.ClassVar[tuple[str, ...]] = ("email",)

    project: "AuthProject"
    parent: "AuthPassword"

    # the subscriber of a change the caller made: nothing more to require
    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(
        self, parameters: AuthPasswordChanged, metadata: OperationMetadata
    ) -> None:
        identities = await self.project.auth.storage.profiles.identities.get_of(
            parameters.profile_uid
        )
        emails = [
            identity.value
            for identity in identities
            if identity.kind in self.IDENTIFIER_KINDS
        ]
        if not emails:
            logger.info("%s: no email to tell of its password", parameters.profile_uid)
            return
        mailer = self.project.mail.mailer
        await asyncio.gather(
            *(
                mailer.send(self.parent._build_changed_mail(parameters, email))
                for email in emails
            )
        )
