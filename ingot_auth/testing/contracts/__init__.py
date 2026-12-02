"""
The contracts of the addon (ADRs 0005, 0010 of the ecosystem): the guarantees of its
public API, as tests a consumer runs on its own classes. Nothing imports them at
runtime. A test case takes a contract and tells what to run it on::

    class AppTagsStorageTestCase(
        AuthTagsStorageContract, unittest.IsolatedAsyncioTestCase
    ):
        async def create_project(self) -> AuthProject:
            ...
"""

__all__ = (
    "AuthActivitiesStorageContract",
    "AuthAttemptsCacheContract",
    "AuthAttrsStorageContract",
    "AuthCallersCacheContract",
    "AuthIdentitiesStorageContract",
    "AuthMembersStorageContract",
    "AuthProfileValuesStorageContract",
    "AuthProfilesStorageContract",
    "AuthRegistriesCacheContract",
    "AuthPinsStorageContract",
    "AuthSecretsStorageContract",
    "AuthSessionAttrsStorageContract",
    "AuthSessionPresetsStorageContract",
    "AuthSessionsCacheContract",
    "AuthSessionsStorageContract",
    "AuthSignUpRecordsStorageContract",
    "AuthStorageTransactionsContract",
    "AuthTagsStorageContract",
    "create_record",
    "create_session",
)

from .activities import AuthActivitiesStorageContract, create_record
from .access import AuthMembersStorageContract
from .cache import (
    AuthAttemptsCacheContract,
    AuthCallersCacheContract,
    AuthRegistriesCacheContract,
    AuthSessionsCacheContract,
)
from .profiles import (
    AuthIdentitiesStorageContract,
    AuthProfileValuesStorageContract,
    AuthProfilesStorageContract,
    AuthPinsStorageContract,
    AuthSecretsStorageContract,
)
from .sessions import AuthSessionsStorageContract, create_session
from .sign_up import AuthSignUpRecordsStorageContract
from .storage import (
    AuthAttrsStorageContract,
    AuthSessionAttrsStorageContract,
    AuthSessionPresetsStorageContract,
    AuthTagsStorageContract,
)
from .transactions import AuthStorageTransactionsContract
