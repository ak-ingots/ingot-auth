"""
The storages of the auth: the interfaces a backend in
``ingot_auth.contrib.storages`` implements, with what they keep and what they
raise, depending on no other part of the auth. :class:`AuthStorage` is the
facade, a unit a subdomain, the profiles, the sessions, the sign-up, the
access, and the activity log, with the transactions of the backend over all
of them.
"""

__all__ = (
    "AuthAccessStorage",
    "AuthActivityAction",
    "AuthActivityQuery",
    "AuthActivityRecord",
    "AuthClosedSessionQuery",
    "AuthDailySlicing",
    "AuthIdentity",
    "AuthIdentityConflictError",
    "AuthIdentityError",
    "AuthIdentityNotFoundError",
    "AuthMembership",
    "AuthMonthlySlicing",
    "AuthPin",
    "AuthPinNotFoundError",
    "AuthProfile",
    "AuthProfileConflictError",
    "AuthProfileError",
    "AuthProfileNotFoundError",
    "AuthProfileSecrets",
    "AuthProfilesStorage",
    "AuthSecretChangedError",
    "AuthSecretNotFoundError",
    "AuthSessionCloseReason",
    "AuthSessionError",
    "AuthSessionNotFoundError",
    "AuthSessionRecord",
    "AuthSessionsStorage",
    "AuthSignUpRecord",
    "AuthSignUpRecordNotFoundError",
    "AuthSignUpStorage",
    "AuthSlice",
    "AuthSliceNotDeletableError",
    "AuthSliceNotFoundError",
    "AuthStorage",
    "AuthTransactionError",
    "AuthWriteConflictError",
    "AuthWeeklySlicing",
    "AuthYearlySlicing",
    "BaseAuthActivitiesStorage",
    "BaseAuthArchiveStorage",
    "BaseAuthClosedSessionsStorage",
    "BaseAuthIdentitiesStorage",
    "BaseAuthMembersStorage",
    "BaseAuthPinsStorage",
    "BaseAuthSecretsStorage",
    "BaseAuthSignUpRecordsStorage",
    "BaseAuthSlicing",
    "check_owner",
)

import abc
import asyncio
import contextlib
import contextvars
import datetime
import random
import types
import typing as t

from ingots.puer import Slot, Unit

from .access import AuthAccessStorage, AuthMembership, BaseAuthMembersStorage
from .activities import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthActivityRecord,
    BaseAuthActivitiesStorage,
)
from .archive import (
    AuthDailySlicing,
    AuthMonthlySlicing,
    AuthSlice,
    AuthSliceNotDeletableError,
    AuthSliceNotFoundError,
    AuthWeeklySlicing,
    AuthYearlySlicing,
    BaseAuthArchiveStorage,
    BaseAuthSlicing,
)
from .errors import AuthTransactionError, AuthWriteConflictError
from .owners import check_owner, get_owner, set_owner
from .profiles import (
    AuthIdentity,
    AuthIdentityConflictError,
    AuthIdentityError,
    AuthIdentityNotFoundError,
    AuthPin,
    AuthPinNotFoundError,
    AuthProfile,
    AuthProfileConflictError,
    AuthProfileError,
    AuthProfileNotFoundError,
    AuthProfileSecrets,
    AuthProfilesStorage,
    AuthSecretChangedError,
    AuthSecretNotFoundError,
    BaseAuthIdentitiesStorage,
    BaseAuthPinsStorage,
    BaseAuthSecretsStorage,
)
from .sessions import (
    AuthClosedSessionQuery,
    AuthSessionCloseReason,
    AuthSessionError,
    AuthSessionNotFoundError,
    AuthSessionRecord,
    AuthSessionsStorage,
    BaseAuthClosedSessionsStorage,
)
from .sign_up import (
    AuthSignUpRecord,
    AuthSignUpRecordNotFoundError,
    AuthSignUpStorage,
    BaseAuthSignUpRecordsStorage,
)

if t.TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping

    from ingots.defaults import Project


# the transactions of the current context, by their storages: one variable
# of the module, as the context keeps its variables for good; a new mapping
# on every change, so a task does not see what another sets
_transactions: "contextvars.ContextVar[Mapping[AuthStorage, object]]" = (
    contextvars.ContextVar(
        "ingot_auth.storages.transactions", default=types.MappingProxyType({})
    )
)


class AuthStorage(Unit):
    """
    The storage of the auth, every part of it abstract: a backend extends
    it with its own, and the project declares it in the slot of the auth.

    A transaction of the backend spans its storages: what is written in it
    is kept by :meth:`commit` and undone by :meth:`rollback`, all of it.
    :meth:`transaction` is the usual way; the methods are there for who
    begins in one place and ends in another. The transaction is of the
    current context, so of a task of asyncio: the storages of the backend
    reach it with :meth:`get_transaction`.
    """

    # in seconds, before each try again to take a profile another transaction
    # has: none, and a backend waits in its _begin() or refuses at once
    LOCK_DELAYS: t.ClassVar[tuple[float, ...]] = ()

    # the project of the defaults of ingots: its events, which a transaction
    # holds; the storage depends on no other part of the auth
    project: "Project"

    profiles = Slot(AuthProfilesStorage)  # type: ignore[type-abstract]
    sessions = Slot(AuthSessionsStorage)  # type: ignore[type-abstract]
    sign_up = Slot(AuthSignUpStorage)
    access = Slot(AuthAccessStorage)
    activities = Slot(BaseAuthActivitiesStorage)  # type: ignore[type-abstract]

    @t.final
    def get_transaction(self) -> object | None:
        """
        What the backend keeps of the transaction of the current context, a
        session of its client, say; ``None`` outside one.
        """
        return _transactions.get().get(self)

    @t.final
    async def begin(self, *, owner: str | None, is_waiting: bool = True) -> None:
        """
        Begins a transaction of an owner in the current context, the uid of
        a profile, or ``None`` of the global data (ADR 0021): a storage of
        the data of an owner refuses the write of another in it. The global
        data, an identity, it takes whatever its
        owner: the sign-up writes an identity and its profile in one, a debt
        till the data of the owners lives in regions. The slices of the
        archives are cut before it.

        It takes the profile for itself till it ends: another one of the same
        owner waits for a while, then is refused, at once if not
        ``is_waiting``, so that what a transaction reads of its owner stays so
        till its commit, and two never meet.

        :raises AuthTransactionError: one is begun already.
        :raises AuthWriteConflictError: another one has the profile.
        """
        if self.get_transaction() is not None:
            raise AuthTransactionError.for_begun()
        now = self._get_now()
        for archive_unit in (self.activities, self.sessions.closed):
            await archive_unit.prepare(now)
        transaction = await self._take_owner(owner, is_waiting)
        _transactions.set({**_transactions.get(), self: transaction})
        set_owner((owner,))

    @t.final
    async def commit(self) -> None:
        """
        Keeps what the transaction of the current context wrote, and ends it.

        :raises AuthTransactionError: none is begun.
        """
        transaction = self._end()
        await self._commit(transaction)

    @t.final
    async def rollback(self) -> None:
        """
        Undoes what the transaction of the current context wrote, and ends it.

        :raises AuthTransactionError: none is begun.
        """
        transaction = self._end()
        await self._rollback(transaction)

    @t.final
    @contextlib.asynccontextmanager
    async def transaction(
        self, *, owner: str | None, is_waiting: bool = True
    ) -> "AsyncIterator[None]":
        """
        A transaction of an owner around a block, as :meth:`begin` tells:
        committed when the block ends, rolled back when it raises. Inside
        another, it is that one, of the same owner. It holds the events
        published in its block, ``project.events`` of ingots: they go once it
        commits, when the outermost hold ends, and are dropped when it rolls
        back or fails to commit.

        :raises AuthTransactionError: inside one of another owner.
        :raises AuthWriteConflictError: another one has the profile, or a
            write out of any met one of this.
        """
        if self.get_transaction() is not None:
            if (begun := get_owner()) is not None and begun[0] != owner:
                raise AuthTransactionError.for_owner(begun[0], str(owner))
            yield
            return
        async with self.project.events.hold() as held:
            await self.begin(owner=owner, is_waiting=is_waiting)
            try:
                yield
            except BaseException as error:
                held.discard()
                await self.rollback()
                self._raise_for_conflict(error)
                raise
            try:
                await self.commit()
            except BaseException as error:
                held.discard()
                self._raise_for_conflict(error)
                raise

    async def _take_owner(self, owner: str | None, is_waiting: bool) -> object:
        """Begins a transaction of the backend, again while another has its owner."""
        delays = iter(self.LOCK_DELAYS if is_waiting else ())
        while True:
            try:
                return await self._begin(owner)
            except Exception as error:
                if not self._is_conflict(error):
                    raise
                if (delay := next(delays, None)) is None:
                    raise AuthWriteConflictError.create() from error
            # about it, so that two which met do not meet again
            await asyncio.sleep(delay * random.uniform(0.5, 1.5))

    def _raise_for_conflict(self, error: BaseException) -> None:
        if self._is_conflict(error):
            raise AuthWriteConflictError.create() from error

    def _is_conflict(self, error: BaseException) -> bool:
        """
        Whether an error of the backend tells that another writer has what a
        transaction takes or writes, nothing of it kept; none does by default.
        """
        return False

    @abc.abstractmethod
    async def _begin(self, owner: str | None) -> object:
        """
        Begins a transaction of the backend and takes the profile of its owner,
        if any, till its end, whatever ends it: a lock of the backend itself, a
        write in the document of the profile, ``SELECT ... FOR UPDATE``, never a
        mark which a process killed would leave. Gives what the backend keeps of
        it; raises, nothing begun, what :meth:`_is_conflict` tells when another
        transaction has the profile.
        """
        raise NotImplementedError(f"{type(self).__qualname__}._begin")

    @abc.abstractmethod
    async def _commit(self, transaction: object) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._commit")

    @abc.abstractmethod
    async def _rollback(self, transaction: object) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._rollback")

    def _get_now(self) -> datetime.datetime:
        return datetime.datetime.now(datetime.UTC)

    def _end(self) -> object:
        transactions = dict(_transactions.get())
        transaction = transactions.pop(self, None)
        if transaction is None:
            raise AuthTransactionError.for_not_begun()
        _transactions.set(transactions)
        set_owner(None)
        return transaction
