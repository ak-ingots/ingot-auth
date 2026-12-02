# Storages

The storage keeps what lives years: the profiles, their identities and
secrets, the registries of the tags and the attributes, the sessions, open
and closed, the records of the sign-ups and the memberships of the groups.
`AuthStorage` is the facade, with the transactions of a backend over all
its storages: what belongs together, the end of a sign-up, is written in
one.

A transaction is of an owner (ADR 0021 of the ecosystem):
`transaction(owner=uid)`, the uid of the profile whose data it writes, or
`owner=None` of the global data. The storages of the data of a profile,
the profile, its values, its secrets and PIN, its sessions, its
memberships, its record of the sign-up, refuse in it the write of another
owner, `AuthTransactionError`, whatever the backend, as the row level
security of SQL would; the global data, the identities and the
registries, they take in any, the sign-up writing an identity and its
profile in one, a debt till the data of the owners lives in regions. A
backend may pick the database of an owner by it one day; a job over every
owner, a sweep, takes a transaction an owner.

## In memory

`AuthMemoryStorage` of `ingot_auth.contrib.storages.memory`, with no extra,
for the tests and the addon run on its own: what it stores is gone with the
project.

```python
from ingot_auth.contrib.storages.memory import AuthMemoryStorage


class AppAuthUnit(AuthUnit):
    storage = Slot(AuthMemoryStorage)
```

## MongoDB

`AuthMongoDbStorage` of `ingot_auth.contrib.storages.mongodb`, with the
extra `pymongo`, on a client of
[ingot-pymongo](https://github.com/ak-ingots/ingot-pymongo): the project
joins `MongoDbProject`, its settings and logging joined with those of the
auth.

```sh
uv add 'ingot-auth[pymongo]'
```

```python
from ingot_pymongo import MongoDbProject
from ingot_pymongo.logging import MongoDbLoggingUnit
from ingot_pymongo.settings import MongoDbSettingsUnit
from ingot_pymongo.settings.configs import MongoDbConfigs

from ingot_auth.contrib.storages.mongodb import (
    AuthMongoDbActivitiesStorage,
    AuthMongoDbStorage,
)
from ingot_auth.storages import AuthMonthlySlicing


class AppConfigs(AuthConfigs, MongoDbConfigs):
    pass


class AppSettingsUnit(AuthSettingsUnit, MongoDbSettingsUnit):
    configs = Slot(AppConfigs)


class AppLoggingUnit(AuthLoggingUnit, MongoDbLoggingUnit):
    project: "AppProject"  # of both, for mypy


class AppActivitiesStorage(AuthMongoDbActivitiesStorage):
    slicing = Slot(AuthMonthlySlicing)


class AppStorage(AuthMongoDbStorage):
    activities = Slot(AppActivitiesStorage)


class AppAuthUnit(AuthUnit):
    storage = Slot(AppStorage)
    cache = Slot(AuthMemoryCache)


class AppProject(AuthProject, MongoDbProject):
    settings = Slot(AppSettingsUnit)
    logging = Slot(AppLoggingUnit)
    auth = Slot(AppAuthUnit)
```

The storage takes the client `default` of ingot-pymongo, configured by
`MONGODB_DEFAULT_*`, the database `ingot_auth`, a collection a storage,
created with its indexes on its first use; but those of a profile share
two: its values in the document of the profile, `auth_profiles`, so that
one read gives both, and its password and its PIN in one document of its
secrets, `auth_profiles_secrets`, apart, so that what reads a profile never
reads them; and the activity log, an archive, a collection a slice,
`auth_activities_202612010000`, its slices in a registry of every archive,
`auth_slices`, cut out of the transactions, the slicing the application
declares ([activities](../guide/activities.md)). A subclass changes what it
chooses, not a config: the client by the hook `_get_client()` of the
storage and `_mongodb_get_client()` of each collection, the names by
`MONGODB_DATABASE` and `MONGODB_COLLECTION`.

MongoDB takes transactions on a replica set only: run a replica set, of
one node if that is all there is. A transaction may fail on a conflict with
another, with the label `TransientTransactionError`: retrying it is the
caller's.
