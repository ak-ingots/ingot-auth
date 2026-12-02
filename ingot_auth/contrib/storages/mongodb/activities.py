"""The activity log in MongoDB."""

__all__ = ("AuthMongoDbActivitiesStorage",)

import decimal
import typing as t

import bson

from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthActivityRecord,
    AuthSlice,
    BaseAuthActivitiesStorage,
)

from .archive import AuthMongoDbArchiveMixin

if t.TYPE_CHECKING:
    from pymongo.asynchronous.collection import AsyncCollection

    from .collection import Document


class AuthMongoDbActivitiesStorage(AuthMongoDbArchiveMixin, BaseAuthActivitiesStorage):
    """
    The activity log in MongoDB, an archive: a document a record in the
    collection of its slice, its ``_id`` the order it came in; a decimal of a
    context a ``Decimal128``, given back a decimal.
    """

    MONGODB_ARCHIVE: t.ClassVar[str] = "auth_activities"

    @t.override
    async def _append(self, kept: AuthSlice, record: AuthActivityRecord) -> None:
        collection = await self._mongodb_get_slice(kept)
        await collection.insert_one(
            {
                "who": record.who,
                "session_uid": record.session_uid,
                "action": record.action.value,
                "entity_type": record.entity_type,
                "entity_uid": record.entity_uid,
                "context": _build_bson(record.context),
                "run_uid": record.run_uid,
                "when": record.when,
            },
            session=self._mongodb_get_session(),
        )

    @t.override
    async def _find(
        self, kept: AuthSlice, query: AuthActivityQuery
    ) -> tuple[AuthActivityRecord, ...]:
        collection = await self._mongodb_get_slice(kept)
        conditions: dict[str, object] = {
            field: value
            for field, value in (
                ("entity_type", query.entity_type),
                ("entity_uid", query.entity_uid),
                ("who", query.who),
                ("session_uid", query.session_uid),
                ("action", query.action and query.action.value),
            )
            if value is not None
        }
        span = {
            operator: moment
            for operator, moment in (("$gte", query.since), ("$lt", query.until))
            if moment is not None
        }
        if span:
            conditions["when"] = span
        documents = (
            collection.find(conditions, session=self._mongodb_get_session())
            .sort([("when", -1), ("_id", -1)])
            .limit(query.limit)
        )
        return tuple([_build_record(document) async for document in documents])

    @t.override
    async def _mongodb_create_slice_indexes(
        self, collection: "AsyncCollection[Document]"
    ) -> None:
        await collection.create_index(
            [("entity_type", 1), ("entity_uid", 1), ("when", -1)]
        )
        await collection.create_index([("who", 1), ("when", -1)])
        await collection.create_index([("session_uid", 1), ("when", -1)])
        await collection.create_index([("when", -1)])


def _build_record(document: "Document") -> AuthActivityRecord:
    return AuthActivityRecord(
        who=document["who"],
        session_uid=document["session_uid"],
        action=AuthActivityAction(document["action"]),
        entity_type=document["entity_type"],
        entity_uid=document["entity_uid"],
        context=t.cast("dict[str, object]", _build_value(document["context"])),
        run_uid=document["run_uid"],
        when=document["when"],
    )


def _build_bson(value: object) -> object:
    if isinstance(value, decimal.Decimal):
        return bson.Decimal128(value)
    if isinstance(value, dict):
        return {key: _build_bson(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_build_bson(item) for item in value]
    return value


def _build_value(value: object) -> object:
    if isinstance(value, bson.Decimal128):
        return value.to_decimal()
    if isinstance(value, dict):
        return {key: _build_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_build_value(item) for item in value]
    return value
