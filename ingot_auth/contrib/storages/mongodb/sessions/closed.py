"""The closed sessions in MongoDB."""

__all__ = ("AuthMongoDbClosedSessionsStorage",)

import typing as t

from ingot_auth.storages import (
    AuthClosedSessionQuery,
    AuthSessionCloseReason,
    AuthSessionRecord,
    AuthSlice,
    BaseAuthClosedSessionsStorage,
)

from ..archive import AuthMongoDbArchiveMixin
from ..values import build_attr_values, build_bson_attr_values

if t.TYPE_CHECKING:
    from pymongo.asynchronous.collection import AsyncCollection

    from ..collection import Document


class AuthMongoDbClosedSessionsStorage(
    AuthMongoDbArchiveMixin, BaseAuthClosedSessionsStorage
):
    """
    The closed sessions in MongoDB, an archive: a document a session in the
    collection of the slice of its ``closed_at``, its uid the ``_id``.
    """

    MONGODB_ARCHIVE: t.ClassVar[str] = "auth_sessions_closed"

    @t.override
    async def _append(self, kept: AuthSlice, record: AuthSessionRecord) -> None:
        collection = await self._mongodb_get_slice(kept)
        await collection.insert_one(
            {
                "_id": record.uid,
                "profile_uid": record.profile_uid,
                "method": record.method,
                "token_hash": record.token_hash,
                "attr_values": build_bson_attr_values(record.attr_values),
                "opened_at": record.opened_at,
                "seen_at": record.seen_at,
                "closed_at": record.closed_at,
                "close_reason": record.close_reason and record.close_reason.value,
            },
            session=self._mongodb_get_session(),
        )

    @t.override
    async def _find(
        self, kept: AuthSlice, query: AuthClosedSessionQuery
    ) -> tuple[AuthSessionRecord, ...]:
        collection = await self._mongodb_get_slice(kept)
        conditions: "Document" = {}
        if query.profile_uid is not None:
            conditions["profile_uid"] = query.profile_uid
        documents = (
            collection.find(conditions, session=self._mongodb_get_session())
            .sort([("closed_at", -1), ("_id", -1)])
            .limit(query.limit)
        )
        return tuple([build_session(document) async for document in documents])

    @t.override
    async def _mongodb_create_slice_indexes(
        self, collection: "AsyncCollection[Document]"
    ) -> None:
        await collection.create_index([("profile_uid", 1), ("closed_at", -1)])
        await collection.create_index([("closed_at", -1)])


def build_session(document: "Document") -> AuthSessionRecord:
    """Internal: the record of a document of a session, open or closed."""
    close_reason = document.get("close_reason")
    return AuthSessionRecord(
        uid=document["_id"],
        profile_uid=document["profile_uid"],
        method=document["method"],
        token_hash=document["token_hash"],
        attr_values=build_attr_values(document["attr_values"]),
        opened_at=document["opened_at"],
        seen_at=document["seen_at"],
        closed_at=document.get("closed_at"),
        close_reason=close_reason and AuthSessionCloseReason(close_reason),
    )
