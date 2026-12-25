# ingot-auth

[![PyPI](https://img.shields.io/pypi/v/ingot-auth.svg)](https://pypi.org/project/ingot-auth/)
[![Python](https://img.shields.io/pypi/pyversions/ingot-auth.svg)](https://pypi.org/project/ingot-auth/)
[![ci](https://github.com/ak-ingots/ingot-auth/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ak-ingots/ingot-auth/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://github.com/ak-ingots/ingot-auth/blob/main/LICENSE)
[![Documentation Status](https://app.readthedocs.org/projects/ingot-auth/badge/?version=stable)](https://ingots.readthedocs.io/projects/ingot-auth/en/stable/)

<!-- Links must be absolute: this README also renders on PyPI. -->

The sign-up, the sign-in and the sessions of the users of Ingots
applications. An addon of [Ingots](https://github.com/ak-ingots/ingots).

**Status:** pre-alpha: the metadata for the consumers, all of it over
gRPC, and over HTTP too what a
client of the web needs, the metadata, the methods, the flows, the sessions
and the profile of the caller's own, the JSON of the same contract
transcoded on ingot-starlette, no grpcio; the sign-up and the
sign-in by pluggable methods in steps, a nickname and a password, an email
and a code sent to it in the background by the mailer of ingot-mail,
SMTP among them, over gRPC too; the
policies of what a user types,
operations run together in groups; the groups of the users, declared in the
code, and their members, on the command line and over gRPC; the sessions a
sign-in opens, a token turned into a caller, revoked all at once by an
operator, the expired ones swept by a command; the activity log of every
change of state, read by the auditors; all of it stored in memory or in
MongoDB, cached in memory or in Redis.

## For Consumers

```sh
uv add ingot-auth
```

The stack of a kind of application comes as one extra: `game`, the
transport by gRPC, the storage in MongoDB, the cache in Redis and the mail
by SMTP, as the backend of the
[game](https://github.com/ak-ingots/ingot-auth/tree/main/examples/game)
composes them; `web`, the same over HTTP and JSON, served by uvicorn, as
the [site](https://github.com/ak-ingots/ingot-auth/tree/main/examples/web)
composes them; each run by its scenarios on each change.

```sh
uv add 'ingot-auth[game]'   # or 'ingot-auth[web]'
```

The [documentation](https://ingots.readthedocs.io/projects/ingot-auth/en/stable/)
has the guide, the contrib, the caches, the storages and the transports an
application plugs in, and the Python API.

### Starters

The addon ships two bootstraps of
[ak-py-bootstrap](https://ak-py-bootstrap.readthedocs.io/en/stable/), each a
whole project to run and then edit: `ingot-auth/web`, the auth over HTTP and
JSON on Starlette, `ingot-auth/game`, the auth over gRPC; both on MongoDB,
Redis and SMTP, as the examples `web` and `game` compose them. They build
over `ingots/project`, so with no `--name` an application is flat, and with
one it is a package:

```sh
uvx --from ak-py-bootstrap --with 'ingot-auth[web]' bootstrap build ingot-auth/web
uvx --from ak-py-bootstrap --with 'ingot-auth[game]' bootstrap build ingot-auth/game \
    --name demo-shop --parent shop
```

The file `auth.py` is the preset of the starter: the storage, the cache, the
methods, the sessions, the activities and the step-up it composes. It is
yours once built; change what the application needs there. The next steps
the tool prints name the services the project needs to run.

## Development

Requires [uv](https://docs.astral.sh/uv/) and `make`; uv fetches the
interpreters it needs. `make lint` lints the gRPC contract by
[Buf](https://buf.build/docs/cli/), of the version the ecosystem pins in
[ingots-libs](https://github.com/ak-ingots/ingots-libs/blob/main/.github/actions/setup-buf/version):
cloned inside ingots-libs, as `make clone` there does, it takes that one,
fetched on the first use; alone, install that version on the `PATH`, or give
its path as `BUF`.

```sh
make                 # the target list
make check           # everything CI runs: lint, test, coverage, wheel-test, doc, cl-check
make format          # black
make doc-serve       # build the documentation and serve it
make all             # build the sdist and the wheel into dist/
```

- Every change users should know about adds a news fragment to `changelog.d/`
  (see [its README](https://github.com/ak-ingots/ingot-auth/blob/main/changelog.d/README.md)).
- A release is a pull request setting the version (`uv version X.Y.Z`) and
  collating the changelog (`make cl-build VERSION=X.Y.Z`), then the tag
  `vX.Y.Z` on `main`: the `release` workflow publishes the tested build to
  TestPyPI, tests it as installed from there, then
  publishes it to PyPI. Run by hand, it rehearses on TestPyPI only.
