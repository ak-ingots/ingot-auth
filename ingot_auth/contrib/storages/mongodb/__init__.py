"""
The storage in MongoDB, with the extra ``pymongo``, on a client of ingot-pymongo:
a project joining ``MongoDbProject`` declares it in the slot of its auth,
``storage = Slot(AuthMongoDbStorage)``. A subclass of a storage changes what it
chooses: the client by a hook, the names of the database and the collection.
"""

__all__ = (
    "AuthMongoDbAccessStorage",
    "AuthMongoDbActivitiesStorage",
    "AuthMongoDbClosedSessionsStorage",
    "AuthMongoDbCollectionMixin",
    "AuthMongoDbIdentitiesStorage",
    "AuthMongoDbMembersStorage",
    "AuthMongoDbProfilesStorage",
    "AuthMongoDbPinsStorage",
    "AuthMongoDbSecretsStorage",
    "AuthMongoDbSessionsStorage",
    "AuthMongoDbSignUpRecordsStorage",
    "AuthMongoDbSignUpStorage",
    "AuthMongoDbStorage",
)

import typing as t

from ingots.puer import Slot
from pymongo.errors import ConnectionFailure, PyMongoError

from ingot_auth.storages import AuthStorage

from .access import AuthMongoDbAccessStorage, AuthMongoDbMembersStorage
from .activities import AuthMongoDbActivitiesStorage
from .collection import AuthMongoDbCollectionMixin
from .profiles import (
    AuthMongoDbIdentitiesStorage,
    AuthMongoDbPinsStorage,
    AuthMongoDbProfilesStorage,
    AuthMongoDbSecretsStorage,
)
from .sessions import (
    AuthMongoDbClosedSessionsStorage,
    AuthMongoDbSessionsStorage,
)
from .sign_up import AuthMongoDbSignUpRecordsStorage, AuthMongoDbSignUpStorage

if t.TYPE_CHECKING:
    from ingot_pymongo import MongoDbProject
    from ingot_pymongo.mongodb.clients import BaseMongoDbClient
    from pymongo.asynchronous.client_session import AsyncClientSession


class AuthMongoDbStorage(AuthStorage):
    """
    The storage of the auth in MongoDB. A transaction is one of a session of
    the client of :meth:`_get_client`, which the storages pass to their
    queries: MongoDB takes transactions on a replica set only, of one node
    for the tests. It takes the profile of its owner by a write in its
    document: the server refuses that of a second one at once, and frees the
    profile with the transaction, by itself when the process is gone, after
    ``transactionLifetimeLimitSeconds``.
    """

    LOCK_DELAYS = (0.05, 0.15, 0.4)

    project: "MongoDbProject"

    profiles = Slot(AuthMongoDbProfilesStorage)
    sessions = Slot(AuthMongoDbSessionsStorage)
    sign_up = Slot(AuthMongoDbSignUpStorage)
    access = Slot(AuthMongoDbAccessStorage)
    activities = Slot(AuthMongoDbActivitiesStorage)

    @t.override
    async def _begin(self, owner: str | None) -> object:
        # a transaction sees the collections there were when it began: those
        # the storages create on their first use are created before it
        for path, slot in type(self).slots_walk():
            if issubclass(slot.cls, AuthMongoDbCollectionMixin):
                storage = self.slots_find_entity(path)
                await t.cast(
                    AuthMongoDbCollectionMixin, storage
                )._mongodb_get_collection()
        client = await self._get_client()
        session = client.client.start_session()
        try:
            await session.start_transaction()
            if owner is not None:
                await self.profiles._mongodb_lock(owner, session)
        except BaseException:
            await session.end_session()  # and aborts it
            raise
        return session

    @t.override
    async def _commit(self, transaction: object) -> None:
        session = t.cast("AsyncClientSession", transaction)
        try:
            await session.commit_transaction()
        finally:
            await session.end_session()

    @t.override
    async def _rollback(self, transaction: object) -> None:
        session = t.cast("AsyncClientSession", transaction)
        try:
            await session.abort_transaction()
        finally:
            await session.end_session()

    @t.override
    def _is_conflict(self, error: BaseException) -> bool:
        # the driver puts the label on a connection lost too: no conflict, and
        # run again it would wait for a server that is down each time
        return (
            isinstance(error, PyMongoError)
            and not isinstance(error, ConnectionFailure)
            and error.has_error_label("TransientTransactionError")
        )

    def _get_client(self) -> "BaseMongoDbClient":
        """The client of the transactions, that of the storages by default."""
        return self.project.mongodb.clients.default
