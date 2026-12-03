"""The storage of the profiles in MongoDB."""

__all__ = (
    "AuthMongoDbAttrsStorage",
    "AuthMongoDbIdentitiesStorage",
    "AuthMongoDbProfilesStorage",
    "AuthMongoDbProfileValuesStorage",
    "AuthMongoDbPinsStorage",
    "AuthMongoDbSecretsStorage",
    "AuthMongoDbTagsStorage",
)

import typing as t

from ingots.puer import Slot
from pymongo.errors import DuplicateKeyError

from ingot_auth.storages import (
    AuthProfile,
    AuthProfileSecrets,
    AuthProfileConflictError,
    AuthProfileNotFoundError,
    AuthProfilesStorage,
)

from ..collection import AuthMongoDbCollectionMixin
from .attrs import AuthMongoDbAttrsStorage
from .identities import AuthMongoDbIdentitiesStorage
from .pins import AuthMongoDbPinsStorage
from .secrets import AuthMongoDbSecretsStorage
from .values import AuthMongoDbProfileValuesStorage
from .tags import AuthMongoDbTagsStorage


class AuthMongoDbProfilesStorage(AuthMongoDbCollectionMixin, AuthProfilesStorage):
    """
    The storage of the profiles in MongoDB: a document a profile, its uid the
    ``_id``, its values in it too, by :class:`AuthMongoDbProfileValuesStorage`,
    so that one read gives both; and the storages of its slots. A document
    of values set before its profile was created has no ``created_at``: no
    profile yet, its creation sets it.
    """

    MONGODB_COLLECTION: t.ClassVar[str] = "auth_profiles"

    tags = Slot(AuthMongoDbTagsStorage)
    attrs = Slot(AuthMongoDbAttrsStorage)
    identities = Slot(AuthMongoDbIdentitiesStorage)
    secrets = Slot(AuthMongoDbSecretsStorage)
    pins = Slot(AuthMongoDbPinsStorage)
    values = Slot(AuthMongoDbProfileValuesStorage)

    @t.override
    async def _create(self, profile: AuthProfile) -> None:
        collection = await self._mongodb_get_collection()
        try:
            # a profile there matches not, so the upsert inserts its _id again
            await collection.update_one(
                {"_id": profile.uid, "created_at": {"$exists": False}},
                {"$set": {"created_at": profile.created_at}},
                upsert=True,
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
            {"_id": uid, "created_at": {"$exists": True}},
            session=self._mongodb_get_session(),
        )
        if document is None:
            raise AuthProfileNotFoundError.for_uid(uid)
        return AuthProfile(uid=document["_id"], created_at=document["created_at"])
