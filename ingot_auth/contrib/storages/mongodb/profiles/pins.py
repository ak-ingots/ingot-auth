"""The PINs in MongoDB."""

__all__ = ("AuthMongoDbPinsStorage",)

import typing as t

from pymongo import ReturnDocument

from ingot_auth.storages import AuthPin, AuthPinNotFoundError, BaseAuthPinsStorage

from ..collection import AuthMongoDbCollectionMixin

# a profile of a PIN: its document of secrets has the field
HAS_PIN: t.Final = {"$exists": True}


class AuthMongoDbPinsStorage(AuthMongoDbCollectionMixin, BaseAuthPinsStorage):
    """
    The PINs in MongoDB: in the document of the secrets of a profile, that of
    :class:`AuthMongoDbSecretsStorage`, its field ``pin``, its hash and its
    failures, counted by ``$inc``, so that two processes count both.
    """

    MONGODB_COLLECTION: t.ClassVar[str] = "auth_profiles_secrets"

    @t.override
    async def _put(self, uid: str, secret: str) -> None:
        collection = await self._mongodb_get_collection()
        await collection.update_one(
            {"_id": uid},
            {"$set": {"pin": {"secret": secret, "failures": 0}}},
            upsert=True,
            session=self._mongodb_get_session(),
        )

    @t.override
    async def _get(self, uid: str) -> AuthPin:
        collection = await self._mongodb_get_collection()
        document = await collection.find_one(
            {"_id": uid, "pin": HAS_PIN}, session=self._mongodb_get_session()
        )
        if document is None:
            raise AuthPinNotFoundError.for_uid(uid)
        pin = document["pin"]
        return AuthPin(secret=pin["secret"], failures=pin["failures"])

    @t.override
    async def _delete(self, uid: str) -> None:
        collection = await self._mongodb_get_collection()
        await collection.update_one(
            {"_id": uid}, {"$unset": {"pin": ""}}, session=self._mongodb_get_session()
        )

    @t.override
    async def _add_failure(self, uid: str) -> int:
        collection = await self._mongodb_get_collection()
        document = await collection.find_one_and_update(
            {"_id": uid, "pin": HAS_PIN},
            {"$inc": {"pin.failures": 1}},
            return_document=ReturnDocument.AFTER,
            session=self._mongodb_get_session(),
        )
        if document is None:
            raise AuthPinNotFoundError.for_uid(uid)
        return t.cast(int, document["pin"]["failures"])

    @t.override
    async def _reset_failures(self, uid: str) -> None:
        collection = await self._mongodb_get_collection()
        await collection.update_one(
            {"_id": uid, "pin": HAS_PIN},
            {"$set": {"pin.failures": 0}},
            session=self._mongodb_get_session(),
        )
