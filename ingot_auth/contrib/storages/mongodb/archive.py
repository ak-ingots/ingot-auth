"""An archive in MongoDB."""

__all__ = ("AuthMongoDbArchiveMixin",)

import datetime
import typing as t

from pymongo.errors import DuplicateKeyError

from ingot_auth.storages import AuthSlice

from .collection import AuthMongoDbCollectionMixin

if t.TYPE_CHECKING:
    from pymongo.asynchronous.collection import AsyncCollection

    from .collection import Document


class AuthMongoDbArchiveMixin(AuthMongoDbCollectionMixin):
    """
    An archive in MongoDB: a collection a slice, ``auth_activities_202612010000``,
    created with its indexes before its entry; the registry of the slices of
    every archive the collection of the storage, ``auth_slices``, a document a
    slice, its ``_id`` the archive and its uid, written and read out of the
    transactions; kept by the process till a slice is missed. The count of a
    slice is the estimate of MongoDB.
    """

    MONGODB_COLLECTION: t.ClassVar[str] = "auth_slices"
    # the name of the archive, the prefix of the collections of its slices
    MONGODB_ARCHIVE: t.ClassVar[str]

    _mongodb_slices: tuple[AuthSlice, ...]
    _mongodb_slice_collections: "dict[str, AsyncCollection[Document]]"

    async def _get_slices(self, *, fresh: bool) -> tuple[AuthSlice, ...]:
        if not fresh:
            try:
                return self._mongodb_slices
            except AttributeError:
                pass
        registry = await self._mongodb_get_collection()
        slices = []
        async for document in registry.find({"archive": self.MONGODB_ARCHIVE}):
            slices.append(
                AuthSlice(
                    uid=document["uid"],
                    since=document["since"],
                    until=document["until"],
                    count=0,
                    location=self._mongodb_get_slice_name(document["uid"]),
                )
            )
        self._mongodb_slices = tuple(slices)
        return self._mongodb_slices

    async def _count(self, kept: AuthSlice) -> int:
        collection = await self._mongodb_get_slice(kept)
        return await collection.estimated_document_count()

    async def _add_slice(
        self, uid: str, since: datetime.datetime, until: datetime.datetime
    ) -> None:
        name = self._mongodb_get_slice_name(uid)
        await self._mongodb_create_slice_indexes(
            await self._mongodb_create_collection(name)
        )
        registry = await self._mongodb_get_collection()
        try:
            await registry.insert_one(
                {
                    "_id": f"{self.MONGODB_ARCHIVE}:{uid}",
                    "archive": self.MONGODB_ARCHIVE,
                    "uid": uid,
                    "since": since,
                    "until": until,
                }
            )
        except DuplicateKeyError:
            pass  # cut by another process meanwhile

    async def _delete(self, kept: AuthSlice) -> None:
        registry = await self._mongodb_get_collection()
        await registry.delete_one({"_id": f"{self.MONGODB_ARCHIVE}:{kept.uid}"})
        await self._get_slices(fresh=True)  # the process forgets it
        collection = await self._mongodb_get_slice(kept)
        await collection.drop()
        del self._mongodb_slice_collections[kept.uid]

    @t.final
    async def _mongodb_get_slice(self, kept: AuthSlice) -> "AsyncCollection[Document]":
        """The collection of a slice, which its cut created, kept by the process."""
        try:
            collections = self._mongodb_slice_collections
        except AttributeError:
            collections = self._mongodb_slice_collections = {}
        try:
            return collections[kept.uid]
        except KeyError:
            pass
        collection = await self._mongodb_create_collection(kept.location)
        collections[kept.uid] = collection
        return collection

    @t.final
    def _mongodb_get_slice_name(self, uid: str) -> str:
        return f"{self.MONGODB_ARCHIVE}_{uid}"

    @t.override
    async def _mongodb_create_indexes(
        self, collection: "AsyncCollection[Document]"
    ) -> None:
        await collection.create_index([("archive", 1), ("since", 1)], unique=True)

    async def _mongodb_create_slice_indexes(
        self, collection: "AsyncCollection[Document]"
    ) -> None:
        """The indexes of the collection of a slice but that of ``_id``: none."""
