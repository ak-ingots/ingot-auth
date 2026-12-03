"""The secrets in MongoDB."""

__all__ = ("AuthMongoDbSecretsStorage",)

import typing as t

from ingot_auth.storages import (
    AuthPin,
    AuthProfileSecrets,
    AuthSecretChangedError,
    AuthSecretNotFoundError,
    BaseAuthSecretsStorage,
)

from ..collection import AuthMongoDbCollectionMixin


class AuthMongoDbSecretsStorage(AuthMongoDbCollectionMixin, BaseAuthSecretsStorage):
    """
    The secrets in MongoDB: a document the secrets of a profile, its uid the
    ``_id``, apart from the profile, so that what reads a profile never
    reads them: the hash of its password in ``password``, and its PIN beside
    it, by :class:`AuthMongoDbPinsStorage`, each written alone.
    """

    MONGODB_COLLECTION: t.ClassVar[str] = "auth_profiles_secrets"

    @t.override
    async def _put(self, uid: str, secret: str) -> None:
        collection = await self._mongodb_get_collection()
        await collection.update_one(
            {"_id": uid},
            {"$set": {"password": secret}},
            upsert=True,
            session=self._mongodb_get_session(),
        )

    @t.override
    async def _replace(self, uid: str, old: str, new: str) -> None:
        collection = await self._mongodb_get_collection()
        result = await collection.update_one(
            {"_id": uid, "password": old},
            {"$set": {"password": new}},
            session=self._mongodb_get_session(),
        )
        if result.matched_count == 0:
            raise AuthSecretChangedError.for_uid(uid)

    @t.override
    async def _get(self, uid: str) -> str:
        collection = await self._mongodb_get_collection()
        document = await collection.find_one(
            {"_id": uid, "password": {"$exists": True}},
            session=self._mongodb_get_session(),
        )
        if document is None:
            raise AuthSecretNotFoundError.for_uid(uid)
        return t.cast(str, document["password"])

    @t.final
    async def _mongodb_get_secrets(self, uid: str) -> AuthProfileSecrets:
        """The password and the PIN of a profile, by one read of its document."""
        collection = await self._mongodb_get_collection()
        document = await collection.find_one(
            {"_id": uid}, session=self._mongodb_get_session()
        )
        if document is None:
            return AuthProfileSecrets()
        pin = document.get("pin")
        return AuthProfileSecrets(
            password=document.get("password"),
            pin=pin and AuthPin(secret=pin["secret"], failures=pin["failures"]),
        )
