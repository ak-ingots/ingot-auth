"""The operations of the sessions: of the caller's own, of a profile."""

__all__ = (
    "AuthListClosedSessionsOperation",
    "AuthListClosedSessionsParameters",
    "AuthListOwnSessionsOperation",
    "AuthListSessionsOperation",
    "AuthListSessionsParameters",
    "AuthRevokeAllSessionsOperation",
    "AuthRevokeAllSessionsParameters",
    "AuthRevokeOtherSessionsOperation",
    "AuthRevokeOwnSessionOperation",
    "AuthRevokeOwnSessionParameters",
    "AuthSweepSessionsOperation",
    "AuthSweepSessionsParameters",
)

import typing as t
from dataclasses import dataclass

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions

from ingot_auth.caches import AuthCaller
from ingot_auth.storages import (
    AuthActivityAction,
    AuthClosedSessionQuery,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
)

from .data import AuthOwnSession, AuthSessionExpired, AuthSessionInfo
from .errors import AuthOwnSessionNotFoundError

if t.TYPE_CHECKING:
    from collections.abc import Iterable

    from ingot_auth.project import AuthProject
    from ingot_auth.storages import AuthSessionRecord

    from . import AuthSessionsUnit


class AuthListOwnSessionsOperation(BaseOperation[None, tuple[AuthOwnSession, ...]]):
    """
    The open sessions of the caller, by the time they opened, the current one
    marked; none of a caller of no session, the root.
    """

    project: "AuthProject"
    parent: "AuthSessionsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_LIST_OWN)

    @t.override
    async def _run(
        self, parameters: None, metadata: OperationMetadata
    ) -> tuple[AuthOwnSession, ...]:
        caller = metadata.caller
        if not isinstance(caller, AuthCaller):
            return ()
        return tuple(
            AuthOwnSession(
                uid=session.uid,
                opened_at=session.opened_at,
                seen_at=session.seen_at,
                is_current=session.uid == caller.session_uid,
                context=session.context,
            )
            for session in _by_opening(
                await self.project.auth.storage.sessions.get_open(caller.uid)
            )
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthRevokeOwnSessionParameters:
    """The public uid of a session of the caller's own."""

    session_uid: str


class AuthRevokeOwnSessionOperation(
    BaseOperation[AuthRevokeOwnSessionParameters, None]
):
    """
    Closes an open session of the caller's own, ``REVOKED``, a lost phone, the
    current one too.

    :raises AuthOwnSessionNotFoundError: no open session of the caller has the
        id: one of another is not found either.
    """

    project: "AuthProject"
    parent: "AuthSessionsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_REVOKE_OWN)

    @t.override
    async def _run(
        self, parameters: AuthRevokeOwnSessionParameters, metadata: OperationMetadata
    ) -> None:
        caller = metadata.caller
        if not isinstance(caller, AuthCaller):
            raise AuthOwnSessionNotFoundError.for_uid(parameters.session_uid)
        auth = self.project.auth
        try:
            async for transaction in auth.storage.transactions(owner=caller.uid):
                async with transaction:
                    await self.parent.close(
                        caller.uid,
                        parameters.session_uid,
                        AuthSessionCloseReason.REVOKED,
                    )
                    await auth.activities.record(
                        self.parent,
                        parameters.session_uid,
                        AuthActivityAction.REVOKE,
                        metadata,
                    )
        except AuthSessionNotFoundError:
            raise AuthOwnSessionNotFoundError.for_uid(parameters.session_uid) from None


class AuthRevokeOtherSessionsOperation(BaseOperation[None, int]):
    """
    Closes the open sessions of the caller but the current one, ``REVOKED``,
    and tells how many; none of a caller of no session, the root.
    """

    project: "AuthProject"
    parent: "AuthSessionsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_REVOKE_OWN)

    @t.override
    async def _run(self, parameters: None, metadata: OperationMetadata) -> int:
        caller = metadata.caller
        if not isinstance(caller, AuthCaller):
            return 0
        closed = 0
        for session in await self.project.auth.storage.sessions.get_open(caller.uid):
            if session.uid == caller.session_uid:
                continue
            try:
                async for transaction in self.project.auth.storage.transactions(
                    owner=caller.uid
                ):
                    async with transaction:
                        await self.parent.close(
                            caller.uid,
                            session.uid,
                            AuthSessionCloseReason.REVOKED,
                        )
                        await self.project.auth.activities.record(
                            self.parent,
                            session.uid,
                            AuthActivityAction.REVOKE,
                            metadata,
                        )
            except AuthSessionNotFoundError:
                continue  # closed meanwhile, by another request
            closed += 1
        return closed


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthRevokeAllSessionsParameters:
    """The uid of a profile, whose open sessions are all revoked."""

    profile_uid: str


class AuthRevokeAllSessionsOperation(
    BaseOperation[AuthRevokeAllSessionsParameters, int]
):
    """
    Closes every open session of a profile, ``REVOKED``, a stolen account, and
    tells how many; none of an unknown profile. An operator runs it.
    """

    project: "AuthProject"
    parent: "AuthSessionsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_REVOKE)

    @t.override
    async def _run(
        self, parameters: AuthRevokeAllSessionsParameters, metadata: OperationMetadata
    ) -> int:
        profile_uid = parameters.profile_uid
        closed = 0
        for session in await self.project.auth.storage.sessions.get_open(profile_uid):
            try:
                async for transaction in self.project.auth.storage.transactions(
                    owner=profile_uid
                ):
                    async with transaction:
                        await self.parent.close(
                            profile_uid, session.uid, AuthSessionCloseReason.REVOKED
                        )
                        await self.project.auth.activities.record(
                            self.parent,
                            session.uid,
                            AuthActivityAction.REVOKE,
                            metadata,
                        )
            except AuthSessionNotFoundError:
                continue  # closed meanwhile, by another request
            closed += 1
        return closed


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSweepSessionsParameters:
    """How many open sessions a sweep reads a page, closed in a transaction."""

    page_size: int = 1000


class AuthSweepSessionsOperation(BaseOperation[AuthSweepSessionsParameters, int]):
    """
    Closes every open session the strategy of the lifetime tells expired, with
    its reason, as :meth:`AuthSessionsUnit.authenticate` closes one, and tells
    how many: a page of the storage at a time, each in a transaction of its
    own, so that a sweep stopped halfway keeps what it closed. Its caller is
    in the log, an admin, or ``auth.system``, a job of a schedule.
    """

    project: "AuthProject"
    parent: "AuthSessionsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_SWEEP)

    @t.override
    async def _run(
        self, parameters: AuthSweepSessionsParameters, metadata: OperationMetadata
    ) -> int:
        auth = self.project.auth
        now = self.parent._get_now()
        closed = 0
        after: str | None = None
        while page := await auth.storage.sessions.get_all_open(
            after, parameters.page_size
        ):
            after = page[-1].uid
            for session in page:
                reason = self.parent.lifetime.check(session, now)
                if reason is None:
                    continue
                # a transaction a session: of one owner each (ADR 0021)
                try:
                    async for transaction in auth.storage.transactions(
                        owner=session.profile_uid
                    ):
                        async with transaction:
                            await auth.storage.sessions.close(session, reason, now)
                            await auth.activities.record(
                                self.parent,
                                session.uid,
                                AuthActivityAction.EXPIRE,
                                metadata,
                                context=AuthSessionExpired(reason=reason.value),
                            )
                except AuthSessionNotFoundError:
                    continue  # closed meanwhile, by another request
                await self.parent._forget(session.token_hash)  # once kept closed
                closed += 1
        return closed


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthListSessionsParameters:
    """The uid of a profile."""

    profile_uid: str


class AuthListSessionsOperation(
    BaseOperation[AuthListSessionsParameters, tuple[AuthSessionInfo, ...]]
):
    """
    The open sessions of a profile, by the time they opened, the live ones:
    the closed ones are in the slices of their archive. An operator reads
    them, not the user.
    """

    project: "AuthProject"
    parent: "AuthSessionsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_LIST)

    @t.override
    async def _run(
        self, parameters: AuthListSessionsParameters, metadata: OperationMetadata
    ) -> tuple[AuthSessionInfo, ...]:
        storage = self.project.auth.storage.sessions
        sessions = _by_opening(await storage.get_open(parameters.profile_uid))
        return tuple(_build_info(session) for session in sessions)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthListClosedSessionsParameters(AuthClosedSessionQuery):
    """
    What the closed sessions read match, as :class:`AuthClosedSessionQuery`
    tells, in the slice ``slice_uid``, the newest that began if none.
    """

    slice_uid: str | None = None


class AuthListClosedSessionsOperation(
    BaseOperation[AuthListClosedSessionsParameters, tuple[AuthSessionInfo, ...]]
):
    """
    The closed sessions of a slice, of a profile or of every one, the latest
    closed first, with when and why: the record of the sign-ins, a slice at
    a time; none of an empty archive. An operator reads it.

    :raises AuthSliceNotFoundError: no slice has the uid.
    """

    project: "AuthProject"
    parent: "AuthSessionsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_LIST)

    @t.override
    async def _run(
        self,
        parameters: AuthListClosedSessionsParameters,
        metadata: OperationMetadata,
    ) -> tuple[AuthSessionInfo, ...]:
        slices = self.parent.slices
        slice_uid = parameters.slice_uid
        if slice_uid is None:
            if (current := await slices.get_current()) is None:
                return ()
            slice_uid = current.uid
        query: AuthClosedSessionQuery = parameters
        sessions = await slices.get_archive().find(slice_uid, query)
        return tuple(_build_info(session) for session in sessions)


def _build_info(session: "AuthSessionRecord") -> AuthSessionInfo:
    return AuthSessionInfo(
        uid=session.uid,
        profile_uid=session.profile_uid,
        method=session.method,
        opened_at=session.opened_at,
        seen_at=session.seen_at,
        closed_at=session.closed_at,
        close_reason=session.close_reason,
        context=session.context,
    )


def _by_opening(
    sessions: "Iterable[AuthSessionRecord]",
) -> "tuple[AuthSessionRecord, ...]":
    """The sessions by the time they opened, as a list shows them."""
    return tuple(sorted(sessions, key=lambda session: (session.opened_at, session.uid)))
