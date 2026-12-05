"""
The contracts of the addon (ADRs 0005, 0010 of the ecosystem): the guarantees of its
public API, as tests a consumer runs on its own classes. Nothing imports them at
runtime. A test case takes a contract and tells what to run it on::

    class AppPinsStorageTestCase(
        AuthPinsStorageContract, unittest.IsolatedAsyncioTestCase
    ):
        async def create_project(self) -> AuthProject:
            ...
"""

__all__ = (
    "AuthActivitiesStorageContract",
    "AuthAttemptsCacheContract",
    "AuthCallersCacheContract",
    "AuthIdentitiesStorageContract",
    "AuthMembersStorageContract",
    "AuthProfilesStorageContract",
    "AuthPinsStorageContract",
    "AuthSecretsStorageContract",
    "AuthSessionsCacheContract",
    "AuthSessionsStorageContract",
    "AuthSignUpRecordsStorageContract",
    "AuthStorageTransactionsContract",
    "create_record",
    "create_session",
)

from .access import AuthMembersStorageContract
from .activities import AuthActivitiesStorageContract, create_record
from .cache import (
    AuthAttemptsCacheContract,
    AuthCallersCacheContract,
    AuthSessionsCacheContract,
)
from .profiles import (
    AuthIdentitiesStorageContract,
    AuthPinsStorageContract,
    AuthProfilesStorageContract,
    AuthSecretsStorageContract,
)
from .sessions import AuthSessionsStorageContract, create_session
from .sign_up import AuthSignUpRecordsStorageContract
from .transactions import AuthStorageTransactionsContract
