"""
The sessions: what a sign-in opens and a token stands for, the caller of a
request. Their storage is in :mod:`ingot_auth.storages`, their caches in
:mod:`ingot_auth.caches`.
"""

__all__ = (
    "AuthEvictOldestLimit",
    "AuthFixedLifetime",
    "AuthListClosedSessionsOperation",
    "AuthListClosedSessionsParameters",
    "AuthListOwnSessionsOperation",
    "AuthListSessionsOperation",
    "AuthListSessionsParameters",
    "AuthNoLimit",
    "AuthOwnSessionNotFoundError",
    "AuthRefuseLimit",
    "AuthOwnSession",
    "AuthRevokeAllSessionsOperation",
    "AuthRevokeAllSessionsParameters",
    "AuthRevokeOtherSessionsOperation",
    "AuthRevokeOwnSessionOperation",
    "AuthRevokeOwnSessionParameters",
    "AuthSessionExpired",
    "AuthSessionExpiredError",
    "AuthSessionInfo",
    "AuthSessionsAdminsGroup",
    "AuthSessionsLimitError",
    "AuthSlidingFixedLifetime",
    "AuthSlidingLifetime",
    "AuthSessionSlicesUnit",
    "AuthSessionToken",
    "AuthSessionsUnit",
    "AuthSweepSessionsOperation",
    "AuthSweepSessionsParameters",
    "BaseAuthMaxSessionsLimit",
    "BaseAuthSessionLifetime",
    "BaseAuthSessionsLimit",
)

import contextlib
import dataclasses
import datetime
import hashlib
import logging
import os
import typing as t

from ingots.defaults.operations import (
    OperationsOwner,
    PermissionFlags,
    PermissionsSlot,
)
from ingots.puer import Factory, Slot, Unit

from ingot_auth.access.groups import AuthGroupsOwner
from ingot_auth.callers import AuthCaller
from ingot_auth.profiles.hashes import build_profile_hash
from ingot_auth.step_up import AuthProofState
from ingot_auth.storages import (
    AuthActivityAction,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
    AuthSessionRecord,
    AuthWriteConflictError,
)
from ingot_auth.tokens import build_token

from .data import AuthOwnSession, AuthSessionExpired, AuthSessionInfo, AuthSessionToken
from .errors import (
    AuthOwnSessionNotFoundError,
    AuthSessionExpiredError,
    AuthSessionsLimitError,
)
from .groups import AuthSessionsAdminsGroup
from .lifetimes import (
    AuthFixedLifetime,
    AuthSlidingFixedLifetime,
    AuthSlidingLifetime,
    BaseAuthSessionLifetime,
)
from .limits import (
    AuthEvictOldestLimit,
    AuthNoLimit,
    AuthRefuseLimit,
    BaseAuthMaxSessionsLimit,
    BaseAuthSessionsLimit,
)
from .operations import (
    AuthListClosedSessionsOperation,
    AuthListClosedSessionsParameters,
    AuthListOwnSessionsOperation,
    AuthListSessionsOperation,
    AuthListSessionsParameters,
    AuthRevokeAllSessionsOperation,
    AuthRevokeAllSessionsParameters,
    AuthRevokeOtherSessionsOperation,
    AuthRevokeOwnSessionOperation,
    AuthRevokeOwnSessionParameters,
    AuthSweepSessionsOperation,
    AuthSweepSessionsParameters,
)
from .slices import AuthSessionSlicesUnit

if t.TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterable, Mapping

    from ingots.defaults.operations import OperationMetadata

    from ingot_auth.attrs import AuthAttrValue
    from ingot_auth.project import AuthProject


logger = logging.getLogger(__name__)


class AuthSessionsUnit(AuthGroupsOwner, OperationsOwner, Unit):
    """
    The sessions: the strategy of their lifetime in the slot ``lifetime``
    and the one of their limit in the slot ``limit``, none by default, which
    a project declares. A sign-in makes room, :meth:`make_room`, opens a
    session and gives its token; a request brings the token, and
    :meth:`authenticate` turns it into the caller, from the cache, or from
    the storage and the access on a miss. A change of what a caller holds
    forgets the callers of the profile, :meth:`change_callers`. A signed-in
    user lists its own open sessions and revokes them, one by one or all but
    the current one, by the flags ``auth.grp_signed_in`` grants; an operator
    reads those of a profile, the closed ones too, the record of its
    sign-ins, ``auth sessions list <uid> --closed``, and revokes them all,
    ``auth sessions revoke-all <profile_uid>``; an admin, over the API, or
    the operator, by ``auth sessions sweep``, sweeps the expired ones. The
    group ``auth.sessions.grp_admins`` grants an admin all that.
    """

    class Flags(PermissionFlags):
        """
        The flags of the domain of the sessions, the full name of their unit,
        ``auth.sessions``: each kept for good, as the masks are stored and sent.
        ``auth.grp_signed_in`` grants a signed-in user its own,
        ``auth.sessions.grp_admins`` the listing of those of a profile, the
        record of its sign-ins, their revoking, and the sweep of the expired.
        """

        CAN_LIST_OWN = 1 << 0
        CAN_REVOKE_OWN = 1 << 1
        CAN_LIST = 1 << 2
        CAN_REVOKE = 1 << 3
        CAN_SWEEP = 1 << 4

    # longer than a request takes from its reads to its write in the cache
    FORGOTTEN_CALLER_TERM: t.ClassVar[datetime.timedelta] = datetime.timedelta(
        seconds=10
    )

    project: "AuthProject"

    grp_admins = Slot(AuthSessionsAdminsGroup)

    permissions = PermissionsSlot(Flags)

    op_list_own = Factory(AuthListOwnSessionsOperation)
    op_revoke_own = Factory(AuthRevokeOwnSessionOperation)
    op_revoke_others = Factory(AuthRevokeOtherSessionsOperation)
    op_list = Factory(AuthListSessionsOperation)
    op_list_closed = Factory(AuthListClosedSessionsOperation)
    op_revoke_all = Factory(AuthRevokeAllSessionsOperation)
    op_sweep = Factory(AuthSweepSessionsOperation)

    slices = Slot(AuthSessionSlicesUnit)
    lifetime = Slot(BaseAuthSessionLifetime)  # type: ignore[type-abstract]
    limit = Slot(BaseAuthSessionsLimit)  # type: ignore[type-abstract]

    @t.final
    async def make_room(
        self, uid: str, metadata: "OperationMetadata"
    ) -> "tuple[AuthSessionRecord, ...]":
        """
        Makes room for a session of a profile by the strategy of the limit, in
        the transaction of the sign-in: gives the sessions it closed, which
        :meth:`forget_closed` forgets in the same transaction.

        :raises AuthSessionsLimitError: the strategy refuses the sign-in.
        """
        return await self.limit.make_room(uid, self._get_now(), metadata)

    @t.final
    async def forget_closed(self, sessions: "Iterable[AuthSessionRecord]") -> None:
        """
        Forgets sessions closed in the cache, marked so, as :meth:`close` does:
        before the commit, or a request cancelled at it would leave them.
        """
        for session in sessions:
            await self._forget(session.token_hash)

    @t.final
    async def open(
        self,
        uid: str,
        method: str,
        context: "Mapping[str, AuthAttrValue] | None" = None,
    ) -> AuthSessionToken:
        """
        Opens a session of a profile signed in by a method, with the values
        of the context of its sign-in, and gives its token, 256 random bits
        after the region of the process (:mod:`ingot_auth.tokens`), given
        once, kept by none but the client, with the uid of the session.
        """
        token = build_token(self.project.settings.configs.AUTH_REGION)
        now = self._get_now()
        session = AuthSessionRecord(
            uid=self._create_uid(),
            profile_uid=uid,
            method=method,
            token_hash=_hash_token(token),
            context=dict(context or {}),
            opened_at=now,
            seen_at=now,
        )
        await self.project.auth.storage.sessions.open(session)
        return AuthSessionToken(session_uid=session.uid, token=token)

    @t.final
    async def authenticate(self, token: str) -> AuthCaller:
        """
        The caller of the session of a token: its uid, the uid of the session and
        the permissions of the access, from the cache, or formed on a miss. The
        time the session is seen at is written as the strategy of its lifetime
        says.

        :raises AuthSessionNotFoundError: no open session has the token.
        :raises AuthSessionExpiredError: its session expired, closed now.
        """
        token_hash = _hash_token(token)
        cache_unit = self.project.auth.cache
        now = self._get_now()
        session = await cache_unit.sessions.get(token_hash)
        if session is None:
            session = await self._find(token_hash, now)
        elif self.lifetime.check(session, now) is not None:
            # the session cached may have been seen since, by another process
            try:
                session = await self._find(token_hash, now)
            except AuthSessionNotFoundError:
                await self._forget(token_hash)
                raise
        reason = self.lifetime.check(session, now)
        if reason is not None:
            await self._expire(session, reason, now)
            raise AuthSessionExpiredError.for_reason(reason)
        if self.lifetime.is_touch_due(session, now):
            session = await self._touch(session, now)
        access_unit = self.project.auth.access
        groups_digest = access_unit.groups.get_digest()
        caller = await cache_unit.callers.get(token_hash, groups_digest)
        if caller is None:
            permissions = await access_unit.permissions.get_permissions(
                session.profile_uid
            )
            values = await self.project.auth.profiles.get_own_values(
                session.profile_uid, permissions
            )
            states = await self.project.auth.step_up.get_states(session.profile_uid)
            proofs = tuple(states)
            locked = tuple(k for k, s in states.items() if s is AuthProofState.LOCKED)
            caller = AuthCaller(
                uid=session.profile_uid,
                session_uid=session.uid,
                permissions=permissions,
                profile_hash=build_profile_hash(values, permissions, proofs, locked),
            )
            expires_at = now + self._get_cache_ttl()
            # formed longer than the mark of a change lives, it may be of before
            if self._get_now() - now < self.FORGOTTEN_CALLER_TERM:
                await cache_unit.callers.put(
                    token_hash, groups_digest, caller, expires_at
                )
        return caller

    @t.final
    async def forget_callers(self, uid: str) -> None:
        """
        Forgets the callers of the open sessions of a profile in the cache, the
        sessions kept: the next request of each forms its caller again, signed
        in still. For :attr:`FORGOTTEN_CALLER_TERM` none is cached, so that a
        request that read what a caller holds before a change does not cache
        it after. Called once the storage keeps the change; one made in a
        transaction goes by :meth:`change_callers`.
        """
        until = self._get_now() + self.FORGOTTEN_CALLER_TERM
        callers = self.project.auth.cache.callers
        for session in await self.project.auth.storage.sessions.get_open(uid):
            await callers.forget(session.token_hash, until)

    @t.final
    @contextlib.asynccontextmanager
    async def change_callers(self, uid: str) -> "AsyncIterator[None]":
        """
        The transaction of a change of what the callers of a profile hold, a
        membership of a group: they are forgotten, as :meth:`forget_callers`
        tells, before it commits and after, so that a request cancelled at the
        commit leaves none of before. Inside a transaction of the application,
        which commits later, the application calls :meth:`forget_callers` after
        its commit.
        """
        async with self.project.auth.storage.transaction(owner=uid):
            yield
            await self.forget_callers(uid)
        await self.forget_callers(uid)

    @t.final
    async def revoke(
        self, uid: str, metadata: "OperationMetadata", *, kept: str | None = None
    ) -> int:
        """
        Closes the open sessions of a profile, ``REVOKED``, but the one kept,
        each recorded, all of them in one transaction: how many.
        """
        auth_unit, revoked = self.project.auth, 0
        async with auth_unit.storage.transaction(owner=uid):
            for session in await auth_unit.storage.sessions.get_open(uid):
                if session.uid == kept:
                    continue
                await self._close(session, AuthSessionCloseReason.REVOKED)
                await auth_unit.activities.record(
                    self, session.uid, AuthActivityAction.REVOKE, metadata
                )
                revoked += 1
        return revoked

    @t.final
    async def close(
        self,
        uid: str,
        session_uid: str,
        reason: AuthSessionCloseReason,
    ) -> None:
        """
        Closes an open session of a profile for a reason, kept, and forgets it
        in the cache, marked so: no request caches it again, one before the
        commit of the transaction neither, and the first after it finds it
        closed. Rolled back, it is open still, read from the storage till the
        mark ends. Who closed it, the activity log tells.

        :raises AuthSessionNotFoundError: no open session of the profile has
            the id, or another request closed it meanwhile.
        """
        for session in await self.project.auth.storage.sessions.get_open(uid):
            if session.uid == session_uid:
                break
        else:
            raise AuthSessionNotFoundError.for_uid(session_uid)
        await self._close(session, reason)

    async def _close(
        self, session: AuthSessionRecord, reason: AuthSessionCloseReason
    ) -> None:
        try:
            await self.project.auth.storage.sessions.close(
                session, reason, self._get_now()
            )
        finally:
            await self._forget(session.token_hash)

    def _create_uid(self) -> str:
        """The id of a new session: random, as the uids are."""
        return os.urandom(16).hex()

    def _get_now(self) -> datetime.datetime:
        return datetime.datetime.now(datetime.UTC)

    def _get_cache_ttl(self) -> datetime.timedelta:
        configs = self.project.settings.configs
        return datetime.timedelta(seconds=configs.AUTH_SESSION_CACHE_TTL)

    async def _find(self, token_hash: str, now: datetime.datetime) -> AuthSessionRecord:
        """
        The open session of the hash of a token from the storage, kept in the
        cache; an unknown one leaves no mark there, or anyone would fill it.
        """
        session = await self.project.auth.storage.sessions.find(token_hash)
        await self.project.auth.cache.sessions.put(session, now + self._get_cache_ttl())
        return session

    async def _touch(
        self, session: AuthSessionRecord, now: datetime.datetime
    ) -> AuthSessionRecord:
        """
        Writes the time a session is seen at, in the storage and the cache; left
        to the next request when another transaction has the profile, or in one of
        the application, which may be of another owner.
        """
        storage_unit = self.project.auth.storage
        if storage_unit.get_transaction() is not None:
            return session
        try:
            # a write out of it would fail the closing of the session
            async with storage_unit.transaction(
                owner=session.profile_uid, is_waiting=False
            ):
                await storage_unit.sessions.touch(session.uid, now)
        except AuthWriteConflictError:
            return session
        except AuthSessionNotFoundError:
            await self._forget(session.token_hash)
            raise
        session = dataclasses.replace(session, seen_at=now)
        await self.project.auth.cache.sessions.put(session, now + self._get_cache_ttl())
        return session

    async def _expire(
        self,
        session: AuthSessionRecord,
        reason: AuthSessionCloseReason,
        now: datetime.datetime,
    ) -> None:
        """
        Closes an expired session and forgets it in the cache, recorded in the
        activity log by the server itself, ``auth.system``, in a run of its
        own, which the line of the log tells, to link them.
        """
        auth_unit = self.project.auth
        metadata = self.project.operations.create_metadata(
            caller=auth_unit.get_caller()
        )
        logger.info(
            "the session %s expired, %s, run %s", session.uid, reason, metadata.run_uid
        )
        try:
            async with auth_unit.storage.transaction(
                owner=session.profile_uid, is_waiting=False
            ):
                await auth_unit.storage.sessions.close(session, reason, now)
                await auth_unit.activities.record(
                    self,
                    session.uid,
                    AuthActivityAction.EXPIRE,
                    metadata,
                    context=AuthSessionExpired(reason=reason.value),
                )
        except AuthSessionNotFoundError, AuthWriteConflictError:
            pass  # another request closes it, or the next one does
        await self._forget(session.token_hash)

    async def _forget(self, token_hash: str) -> None:
        """
        Forgets the session of the hash of a token and its caller in the cache,
        for as long as a request could have cached them.
        """
        cache_unit, now = self.project.auth.cache, self._get_now()
        term = max(self._get_cache_ttl(), self.FORGOTTEN_CALLER_TERM)
        await cache_unit.sessions.forget(token_hash, now + term)
        await cache_unit.callers.forget(token_hash, now + self.FORGOTTEN_CALLER_TERM)


def _hash_token(token: str) -> str:
    # sha256: the token is random, a slow hash would buy nothing
    return hashlib.sha256(token.encode()).hexdigest()
