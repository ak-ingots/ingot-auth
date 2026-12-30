# CLAUDE.md

Guidance for Claude Code in this repository. Keep it under 200 lines and do not
repeat what README, `docs/` or the ADRs say: link to them.

## What this is

`ingot-auth`: an addon of [Ingots](https://github.com/ak-ingots/ingots) for
the sign-up, the sign-in and the sessions of the users of an application. The
goal of the core: assume no details, as far as it goes; the application binds
the methods of sign-in, plugs the storage, the cache and the transport. A
library (ADR 0003), Python >= 3.14, part of the
[ak-ingots](https://github.com/ak-ingots) ecosystem; the meta repository
`ingots-libs` holds the ecosystem-wide decisions in `docs/adr/`.

## Layout

The map of the package, part by part, is
[docs/contributing/architecture.md](docs/contributing/architecture.md); read
it before a change that crosses parts. `api/` and `contrib/` have a
`CLAUDE.md` of their own.

- `project.py`, `settings.py`, `logging.py`: `AuthProject` on
  the `MailProject` of ingot-mail, its units, the configs `AUTH_*`.
- `auth.py`: `AuthUnit`, the units of the domains: `profiles/`,
  `sessions/`, `access/`, `activities/`, `metadata/`.
- `cli/`: `AuthCliUnit`, the command line, `auth ...`, the domain of the
  commands, its folders as the tree goes: `cli/profiles/attrs/values.py`
  the commands of `auth profiles attrs values`.
- `methods/`, `policies/`, `sign_up/`, `sign_in/`, `sign_out/`: the methods
  and their flows; `methods/password/` the password of the profile.
- `callers.py`: `AuthCaller`, a user signed in, and `get_signed_in()`.
- `storages/`, `caches/`, `dispatchers.py`: the facades of the backends.
- `api/`: the contract of gRPC and the RPCs the transports share.
- `contrib/`: the backends, the transports, `policies/` that call out.
- `testing/contracts/`: the guarantees a consumer runs (ADR 0005).
- `py_bootstrap/`: the domain `ingot-auth` of ak-py-bootstrap (entry point
  `py_bootstrap`), the starters `web` and `game`, each including
  `ingots/project` and owning its files that differ, the auth preset in
  `auth.py` ported from `examples/<kind>/extensions/auth.py` by hand: a
  change of an example's stack goes into its starter too.
- `examples/game`, `examples/web`: the stacks of the extras, run by their
  scenarios; `perf/game` their load.
- `python -m ingot_auth` runs the addon on its own (prefix `INGOT`), the
  storage in memory.

## Commands

Everything goes through `make` (run `make` alone for the target list); uv
provides the environments and interpreters.

```bash
make check        # what CI runs: lint, test, coverage, wheel-test, doc, cl-check
make lint         # black --check, isort --check, flake8, mypy --strict, buf lint (Buf of ingots-libs)
make test         # unittest on the working tree
make coverage     # the same under coverage, with MongoDB and Redis; fails below 99%
make integration  # the storage in MongoDB, a replica set, and the cache in Redis
make wheel-test   # unittest on the built wheel, PYTHONS="3.14 3.15"
make format       # isort, black
make proto        # the code of the contract, next to its .proto
make doc          # apidoc, then Sphinx; warnings are errors
make doc-serve    # doc, then serve docs/build/ [DOC_HOST=0.0.0.0 DOC_PORT=8000]
```

One test: `uv run python -m unittest tests.test_canary.CanaryTestCase`.

## Rules

The rules of every package, the commits, GitHub, the releases, the code
and the comments, are in the `CLAUDE.md` of the meta repository
(`ingots-libs`, next to this one) and in its `docs/adr/`. Of this package:

- Versions start at 0.1.0: the name holds no older release; a version is
  published only once.
- The supported interpreters are listed in three places with nothing linking
  them: `PYTHONS` in the Makefile, the classifiers and the `wheel` matrix in
  `.github/workflows/ci.yml`. Change them together.
- The guide of the consumers is in `docs/guide/`, published on Read the Docs
  as a subproject of `ingots`, `https://ingots.readthedocs.io/projects/ingot-auth/`;
  a change of what a consumer writes updates it, a change of the map
  `docs/contributing/architecture.md`. The README stays short, the status,
  the install and the link, its links absolute, as PyPI renders it; its
  status and that of `docs/index.md` go together.
- A unit lives in the `__init__.py` of its package, as in `ingots.defaults`,
  or in a module of its name when it has nothing beside it (`settings.py`,
  `logging.py`, `auth.py`). A class takes the prefix `Auth`, so that an
  application imports it under its own name. A unit names its operations
  `op_*`, its groups `grp_*` (named by their full names), its events `ev_*`;
  it holds no command: the commands go in `cli/`, at the path of their
  group in the tree, `Auth*CommandsUnit`, the slot its sub-command, all
  under `AuthCliUnit`, the unit `cli` of `AuthProject`; a base of commands
  of several groups in a module beside them.
- A set of operations has its flags in its unit, a `PermissionFlags` nested
  as `Flags`, bound by the slot `permissions` (`PermissionsSlot`) of the
  unit, an `OperationsOwner`, their domain the full name of the unit; an
  operation builds its permissions by its hook `_get_permissions()`; the
  enum `Permission` of its contract repeats them.
- A method of the catalogue is whole, a plain default for what it sends, so
  that an application plugs only the backends. A variation of behaviour is a
  strategy in a slot, none by default, or a policy in a group.
- The errors of a package live in its `errors.py`, apart from the entity
  they are of, and the package exports them as before.

## Design

The settings it extends are documented in `ingots`:
`docs/defaults/settings.md` and `docs/defaults/addon.md`. The design of the
auth, its stories and slices, is `docs/design/auth/` of the meta repository.
