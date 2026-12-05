"""The storage of the sessions."""

__all__ = (
    "AuthClosedSessionQuery",
    "AuthSessionAttr",
    "AuthSessionAttrSource",
    "AuthSessionCloseReason",
    "AuthSessionError",
    "AuthSessionNotFoundError",
    "AuthSessionPreset",
    "AuthSessionPresetBinding",
    "AuthSessionRecord",
    "AuthSessionsStorage",
    "BaseAuthClosedSessionsStorage",
    "BaseAuthSessionAttrsStorage",
    "BaseAuthSessionPresetsStorage",
)

import abc
import dataclasses
import datetime
import typing as t

from ingots.puer import Slot, Unit

if t.TYPE_CHECKING:
    from .. import AuthStorage

from ..owners import check_owner
from .attrs import BaseAuthSessionAttrsStorage
from .closed import BaseAuthClosedSessionsStorage
from .data import (
    AuthClosedSessionQuery,
    AuthSessionAttr,
    AuthSessionAttrSource,
    AuthSessionCloseReason,
    AuthSessionPreset,
    AuthSessionPresetBinding,
    AuthSessionRecord,
)
from .errors import AuthSessionError, AuthSessionNotFoundError
from .presets import BaseAuthSessionPresetsStorage


class AuthSessionsStorage(Unit):
    """
    The storage of the sessions: the open sessions, what a backend implements,
    and as slots the archive of the closed ones, ``closed``, the records of
    the sign-ins, and the registries, each abstract.
    """

    parent: "AuthStorage"

    attrs = Slot(BaseAuthSessionAttrsStorage)  # type: ignore[type-abstract]
    presets = Slot(BaseAuthSessionPresetsStorage)  # type: ignore[type-abstract]
    closed = Slot(BaseAuthClosedSessionsStorage)  # type: ignore[type-abstract]

    @t.final
    async def open(self, session: AuthSessionRecord) -> None:
        """Keeps a new session, open: its uid and the hash of its token are new."""
        check_owner(session.profile_uid)
        await self._open(session)

    @t.final
    async def find(self, token_hash: str) -> AuthSessionRecord:
        """
        The open session of the hash of a token.

        :raises AuthSessionNotFoundError: none is open with it.
        """
        return await self._find(token_hash)

    @t.final
    async def get_open(self, uid: str) -> tuple[AuthSessionRecord, ...]:
        """
        The open sessions of a profile, in no order: the fastest a backend
        gives them; a consumer sorts them as it needs.
        """
        return await self._get_open(uid)

    @t.final
    async def get_all_open(
        self, after: str | None, limit: int
    ) -> tuple[AuthSessionRecord, ...]:
        """
        A page of the open sessions of every profile, by their uid: at most
        ``limit`` of them, those after the uid ``after``, the last of the page
        before, from the first if ``None``; none past the last.
        """
        return await self._get_all_open(after, limit)

    @t.final
    async def touch(self, session_uid: str, seen_at: datetime.datetime) -> None:
        """
        Writes the time an open session was seen at.

        :raises AuthSessionNotFoundError: no session of the uid is open.
        """
        await self._touch(session_uid, seen_at)

    @t.final
    async def close(
        self,
        session: AuthSessionRecord,
        reason: AuthSessionCloseReason,
        closed_at: datetime.datetime,
    ) -> None:
        """
        Closes an open session for a reason, at a time: moves it from the open
        ones into the slice of its ``closed_at`` of :attr:`closed`, in the
        transaction open, of its profile, or in one of its own; who closed it
        told by the activity log. The session as read: the open one is taken
        by its uid.

        :raises AuthSessionNotFoundError: no session of the uid is open.
        """
        check_owner(session.profile_uid)
        if self.parent.get_transaction() is None:
            # the slice of its closing, before the transaction, as begin()
            # prepares the one of now alone
            await self.closed.prepare(closed_at)
        async with self.parent.transaction(owner=session.profile_uid):
            session = await self._take(session.uid)
            closed = dataclasses.replace(
                session, closed_at=closed_at, close_reason=reason
            )
            await self.closed.append(closed_at, closed)

    @abc.abstractmethod
    async def _open(self, session: AuthSessionRecord) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._open")

    @abc.abstractmethod
    async def _find(self, token_hash: str) -> AuthSessionRecord:
        raise NotImplementedError(f"{type(self).__qualname__}._find")

    @abc.abstractmethod
    async def _get_open(self, uid: str) -> tuple[AuthSessionRecord, ...]:
        raise NotImplementedError(f"{type(self).__qualname__}._get_open")

    @abc.abstractmethod
    async def _get_all_open(
        self, after: str | None, limit: int
    ) -> tuple[AuthSessionRecord, ...]:
        raise NotImplementedError(f"{type(self).__qualname__}._get_all_open")

    @abc.abstractmethod
    async def _touch(self, session_uid: str, seen_at: datetime.datetime) -> None:
        raise NotImplementedError(f"{type(self).__qualname__}._touch")

    @abc.abstractmethod
    async def _take(self, session_uid: str) -> AuthSessionRecord:
        """
        Removes an open session from the open ones, in the transaction open,
        and gives it.

        :raises AuthSessionNotFoundError: no session of the uid is open.
        """
        raise NotImplementedError(f"{type(self).__qualname__}._take")
