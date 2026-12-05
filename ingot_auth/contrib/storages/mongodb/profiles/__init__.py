"""The storage of the profiles in MongoDB."""

__all__ = (
    "AuthMongoDbIdentitiesStorage",
    "AuthMongoDbProfilesStorage",
    "AuthMongoDbPinsStorage",
    "AuthMongoDbSecretsStorage",
)

import datetime
import decimal
import typing as t

from bson.decimal128 import Decimal128
from ingots.puer import Slot
from pymongo.errors import DuplicateKeyError

from ingot_auth.storages import (
    AuthProfile,
    AuthProfileConflictError,
    AuthProfileNotFoundError,
    AuthProfileSecrets,
    AuthProfilesStorage,
)

from ..collection import AuthMongoDbCollectionMixin
from .identities import AuthMongoDbIdentitiesStorage
from .pins import AuthMongoDbPinsStorage
from .secrets import AuthMongoDbSecretsStorage

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrValue


class AuthMongoDbProfilesStorage(AuthMongoDbCollectionMixin, AuthProfilesStorage):
    """
    The storage of the profiles in MongoDB: a document a profile, its uid the
    ``_id``, the values of its attributes in it, under ``attrs`` at the path
    of their full names, ``attrs.auth.profiles.display_name``, each of its
    type of BSON, so that a query takes it as itself, a decimal a
    ``Decimal128``, a date the time of its midnight in UTC; and the storages
    of its slots.
    """

    MONGODB_COLLECTION: t.ClassVar[str] = "auth_profiles"

    identities = Slot(AuthMongoDbIdentitiesStorage)
    secrets = Slot(AuthMongoDbSecretsStorage)
    pins = Slot(AuthMongoDbPinsStorage)

    @t.override
    async def _create(self, profile: AuthProfile) -> None:
        collection = await self._mongodb_get_collection()
        try:
            await collection.insert_one(
                {"_id": profile.uid, "created_at": profile.created_at},
                session=self._mongodb_get_session(),
            )
        except DuplicateKeyError as error:
            raise AuthProfileConflictError.for_uid(profile.uid) from error

    @t.override
    async def _get_secrets(self, uid: str) -> AuthProfileSecrets:
        # the password and the PIN share the document of the secrets
        return await self.secrets._mongodb_get_secrets(uid)

    @t.override
    async def _get(self, uid: str) -> AuthProfile:
        collection = await self._mongodb_get_collection()
        document = await collection.find_one(
            {"_id": uid}, session=self._mongodb_get_session()
        )
        if document is None:
            raise AuthProfileNotFoundError.for_uid(uid)
        return AuthProfile(uid=document["_id"], created_at=document["created_at"])

    @t.override
    async def _get_attr_values(
        self, uid: str, kinds: "Mapping[str, type]"
    ) -> "dict[str, AuthAttrValue]":
        collection = await self._mongodb_get_collection()
        document = await collection.find_one(
            {"_id": uid},
            {f"attrs.{name}": True for name in kinds},
            session=self._mongodb_get_session(),
        )
        values: dict[str, AuthAttrValue] = {}
        for name, kind in kinds.items():
            value: t.Any = (document or {}).get("attrs", {})
            for part in name.split("."):
                value = value.get(part) if isinstance(value, dict) else None
            if value is not None:
                values[name] = _build_value(value, kind)
        return values

    @t.override
    async def _set_attr_value(
        self, uid: str, name: str, value: "AuthAttrValue | None"
    ) -> None:
        collection = await self._mongodb_get_collection()
        path = f"attrs.{name}"
        change = (
            {"$unset": {path: True}}
            if value is None
            else {"$set": {path: _build_bson_value(value)}}
        )
        result = await collection.update_one(
            {"_id": uid}, change, session=self._mongodb_get_session()
        )
        if not result.matched_count:
            raise AuthProfileNotFoundError.for_uid(uid)


def _build_bson_value(value: "AuthAttrValue") -> object:
    if isinstance(value, decimal.Decimal):
        return Decimal128(value)
    # a datetime is a date too: a date alone is not one of BSON
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return datetime.datetime(
            value.year, value.month, value.day, tzinfo=datetime.UTC
        )
    return value


def _build_value(value: object, kind: type) -> "AuthAttrValue":
    if isinstance(value, Decimal128):
        return value.to_decimal()
    if kind is datetime.date and isinstance(value, datetime.datetime):
        return value.date()
    return t.cast("AuthAttrValue", value)
