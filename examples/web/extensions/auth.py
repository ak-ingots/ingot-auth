"""
The auth of the site: the sign-up and the sign-in by the code of an email
alone, the sessions sliding a month, the oldest evicted over the limit, the
replies of a sign-in held to a floor, the activity log strict; MongoDB,
Redis and SMTP. What a starter of the web will give (auth.1.3).
"""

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
from ingot_auth.methods.password import AuthScryptPasswordHasher
from ingot_auth.sessions import (
    AuthEvictOldestLimit,
    AuthNoSessionAttrsDeriver,
    AuthSessionsUnit,
    AuthSlidingFixedLifetime,
)
from ingot_auth.sign_in import AuthFloorTiming, AuthSignInUnit
from ingot_auth.step_up import AuthStepUpUnit
from ingot_auth.step_up.pin import AuthPinUnit
from ingot_auth.storages import AuthMonthlySlicing


class AppMethodsUnit(AuthMethodsUnit):
    email_code = Slot(AuthEmailCodeMethod)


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


class AppPinHasher(AuthScryptPasswordHasher):
    # 16 MiB a hash, as the game measured it for its servers
    SCRYPT_LOG_N = 14
    SCRYPT_P = 5


class AppPin(AuthPinUnit):
    hasher = Slot(AppPinHasher)


class AppStepUpUnit(AuthStepUpUnit):
    # its users sign up by a code, with no password: a PIN they set up
    # right after a sign-in, the kind of the site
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
