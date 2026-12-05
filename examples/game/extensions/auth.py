from ingots.puer import Slot

from ingot_auth.activities import AuthActivitiesUnit, AuthStrictActivityFailure
from ingot_auth.auth import AuthUnit
from ingot_auth.contrib.caches.redis import AuthRedisCache
from ingot_auth.contrib.dispatchers.memory import AuthMemoryDispatcher
from ingot_auth.contrib.storages.mongodb import (
    AuthMongoDbActivitiesStorage,
    AuthMongoDbClosedSessionsStorage,
    AuthMongoDbSessionsStorage,
    AuthMongoDbStorage,
)
from ingot_auth.methods import AuthMethodsUnit
from ingot_auth.methods.email_code import AuthEmailCodeMethod
from ingot_auth.methods.nickname import AuthNicknameMethod
from ingot_auth.methods.password import AuthPassword, AuthScryptPasswordHasher
from ingot_auth.sessions import (
    AuthEvictOldestLimit,
    AuthNoSessionAttrsDeriver,
    AuthSessionsUnit,
    AuthSlidingFixedLifetime,
)
from ingot_auth.sign_in import AuthFloorTiming, AuthSignInUnit
from ingot_auth.step_up import AuthEveryCallGuard, AuthStepUpUnit
from ingot_auth.step_up.pin import AuthPinUnit
from ingot_auth.storages import AuthMonthlySlicing


class AppPasswordHasher(AuthScryptPasswordHasher):
    # of a like defence by OWASP, 16 MiB a hash and half the CPU of the
    # default on the servers of the game, as their load measured
    SCRYPT_LOG_N = 14
    SCRYPT_P = 5


class AppPassword(AuthPassword):
    hasher_default = Slot(AppPasswordHasher)


class AppMethodsUnit(AuthMethodsUnit):
    nickname = Slot(AuthNicknameMethod)
    email_code = Slot(AuthEmailCodeMethod)
    password = Slot(AppPassword)


class AppSessionsUnit(AuthSessionsUnit):
    lifetime = Slot(AuthSlidingFixedLifetime)
    deriver = Slot(AuthNoSessionAttrsDeriver)
    limit = Slot(AuthEvictOldestLimit)


class AppSignInUnit(AuthSignInUnit):
    timing = Slot(AuthFloorTiming)


class AppActivitiesUnit(AuthActivitiesUnit):
    failure = Slot(AuthStrictActivityFailure)


class AppActivitiesStorage(AuthMongoDbActivitiesStorage):
    slicing = Slot(AuthMonthlySlicing)


class AppClosedSessionsStorage(AuthMongoDbClosedSessionsStorage):
    slicing = Slot(AuthMonthlySlicing)


class AppSessionsStorage(AuthMongoDbSessionsStorage):
    closed = Slot(AppClosedSessionsStorage)


class AppStorage(AuthMongoDbStorage):
    sessions = Slot(AppSessionsStorage)
    activities = Slot(AppActivitiesStorage)


class AppPin(AuthPinUnit):
    hasher = Slot(AppPasswordHasher)


class AppStepUpUnit(AuthStepUpUnit):
    # its protected operations, the deletions of the registries, proved by
    # the password or a PIN every call: what a manager deletes it confirms
    default = Slot(AuthEveryCallGuard)
    pin = Slot(AppPin)


class AppAuthUnit(AuthUnit):
    storage = Slot(AppStorage)
    cache = Slot(AuthRedisCache)
    dispatcher = Slot(AuthMemoryDispatcher)
    methods = Slot(AppMethodsUnit)
    sessions = Slot(AppSessionsUnit)
    sign_in = Slot(AppSignInUnit)
    activities = Slot(AppActivitiesUnit)
    step_up = Slot(AppStepUpUnit)
