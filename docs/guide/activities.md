# Activities

The auth keeps a log of every change of state of its entities, by
[ADR 0015](https://github.com/ak-ingots/ingots-libs/blob/main/docs/adr/0015-keep-an-activity-log-in-each-addon.md):
who changed what and when, written by the operation of the change, in its
transaction. A read is never recorded, nor a refusal.

A record tells its actor, `who`, the uid of the caller, `root` on the
command line, `auth.system` for what the server does by itself, and the
session of the caller, `session_uid`, none of a caller of none; its
`action`, create, update, delete, or a verb of the domain, `bind`,
`sign_in`; the type of its entity, the full name of its unit,
`auth.profiles.tags`, and its id; its `context`, what the change was, the
attributes the code of its time wrote, none for many: a tag created tells
nothing more, an attribute its name and its type; the uid of its run, of
the request or of a job; its time. A record stays as it was written: a
reader assumes no attribute of a type of entity, and shows the set each
record has.

## A failure to write it

What a failure to write a record does is a strategy in the slot `failure`
of `auth.activities`, which the application declares:

```python
class AppActivitiesUnit(AuthActivitiesUnit):
    failure = Slot(AuthStrictActivityFailure)
```

`AuthStrictActivityFailure` fails the change with the error, the
transaction rolled back, so that no change goes without its record;
`AuthSwallowActivityFailure` logs it at `ERROR`, with the record, and lets
the change through. `python -m ingot_auth` is strict.

## The slices

The log is an archive: its records are kept in slices of time, a slice a
collection of MongoDB, so that a search reads one slice and an operator
deals with the old ones, an export, a deletion, as it decides. How the log
is sliced is a strategy in the slot `slicing` of its storage, which the
application declares: by the day, the ISO week, the month, the year, in
UTC, or its own:

```python
class AppActivitiesStorage(AuthMongoDbActivitiesStorage):
    slicing = Slot(AuthMonthlySlicing)


class AppStorage(AuthMongoDbStorage):
    activities = Slot(AppActivitiesStorage)
```

The storage cuts the slices itself, before a transaction begins, so that
the transaction writes into a slice that was there before it: the slice of
now, and the next one in its last day. A slicing changed in the code takes
the next slice, its first a part of its period; the slices kept keep their
bounds, kept in a registry, `auth_slices`, never read from the names. A
pause leaves no empty slices, a gap. `python -m ingot_auth` slices by the
month.

## The auditors

The auditors read the log, the members of `auth.activities.grp_auditors`,
by the flag `CAN_READ` of `auth.activities`, a slice at a time, the newest
that began if none is given, filtered by the entity, the actor, its
session, the action and a span of time, the newest first; they list the
slices by the flag `CAN_LIST` of `auth.activities.slices`, the newest first,
with their bounds, how many records, approximate in MongoDB, and where the
storage keeps each, for an export by its tools:

```console
$ python -m app auth activities slices list
202612010000	2026-12-01T00:00:00+00:00	2027-01-01T00:00:00+00:00	5	auth_activities_202612010000
202611010000	2026-11-01T00:00:00+00:00	2026-12-01T00:00:00+00:00	1204	auth_activities_202611010000
$ python -m app auth activities list --slice 202611010000 --entity auth.profiles.tags:1
2026-11-15T12:00:00+00:00	root	-	create	auth.profiles.tags	1	9f2c…
```

Over gRPC, `ListActivities` of the service `Activities` of
`ingot_auth.api.activities.v1`, its `slice_uid`, and `ListSlices` of the
service `Slices` of `ingot_auth.api.activities.slices.v1`, in
`AuthGrpcActivitiesBinding`, which `AuthGrpcAdminBinding` takes; its
context a struct, a decimal and a time in it as texts. A slice of nothing
is `NOT_FOUND`, `SLICE_NOT_FOUND`, its uid in the metadata.

## The old slices

What to do with the history is the operator's: export a slice by the
tools of the storage, where its listing tells it is, `mongoexport
--collection auth_activities_202610010000`, to a store of its own, or not;
then delete it. The oldest slice alone, and ended, so that the archive has
one start and no record is written into a slice gone; its records go with
it; the log records it, `delete` of `auth.activities.slices`, its bounds and
its count in the context. By the flag `CAN_DELETE` of `auth.activities.slices`,
which no group of the core grants, never the auditors: root on the command
line, or a group of the application:

```console
$ python -m app auth activities slices delete 202610010000
202610010000	2026-10-01T00:00:00+00:00	2026-11-01T00:00:00+00:00	1204	auth_activities_202610010000
```

Over gRPC, `DeleteSlice` of `Slices`. A slice not the oldest, or not ended,
is `FAILED_PRECONDITION`, `SLICE_NOT_DELETABLE`. The closed sessions are
deleted alike, `auth sessions slices delete` ({doc}`sessions`).

## Recording a change

An operation of the auth, or of an addon of it, records its change in its
transaction, its unit giving the type of the entity, a context if it needs
one, a dataclass extending `AuthActivityContext`, never a secret in it. A
transaction is of an owner, the uid of the profile whose data it writes, or
`None` of the global data, a registry here:

```python
async with self.project.auth.storage.transaction(owner=None):
    await storage.create(attr)
    await self.project.auth.activities.record(
        self.parent,
        str(attr.uid),
        AuthActivityAction.CREATE,
        metadata,
        context=AuthAttrCreated(name=attr.name, type=attr.type.value),
    )
```

## What the core records

| Entity | Action | Context |
|---|---|---|
| `auth.profiles` | `create`, by a sign-up | the method, the kind of its identifier |
| `auth.profiles` | `bind`, the identifier of a sign-up | its kind, never its value |
| `auth.profiles` | `update`, the tags set | `tag_uids` |
| `auth.profiles` | `update`, the values set | `attr_values`, by the ids of the attributes |
| `auth.sessions` | `sign_in` | the uid of the profile, the method |
| `auth.sessions` | `sign_out`, `revoke` | none |
| `auth.sessions` | `expire`, by `auth.system`, or by the caller of a sweep | the reason |
| `auth.access.members` | `bind`, `unbind` a profile, the uid | the group |
| the registries | `create`, `update` renamed, `delete` | an attribute created its name, type and source, renamed its name |
| `auth.sessions.presets` | `bind`, `unbind` an attribute | its id, whether required |

A session expiring is closed by the server, `auth.system`, in a run of its own,
which the line of the log of the server tells: `the session … expired, …,
run …`; a sweep closes those expired in its run, by its caller.
