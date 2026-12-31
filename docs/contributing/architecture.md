# Architecture

A map of `ingot_auth` for its contributors: where each part lives and what
it leans on. What a consumer writes is in the {doc}`guide <../guide/index>`.

## The project and its units

- `AuthProject` (`project.py`) extends the `MailProject` of ingot-mail,
  whose mailer sends the mail of the methods. It takes:
  - `AuthSettingsUnit` (`settings.py`) with its `AuthConfigs`, named
    `AUTH_*`;
  - `AuthLoggingUnit` (`logging.py`), the logger `ingot_auth`;
  - `AuthUnit` (`auth.py`), the auth of the project, holding the units
    below, and its caller, `auth.system` of `get_caller()`, of a call
    bearing no token and of the server, with what `auth.grp_system` grants;
  - `AuthCliUnit` (`cli/`), its command line, `auth ...`: the commands of
    the domains, in folders as the tree goes, `cli/sessions/slices.py`
    those of `auth sessions slices`.
- `python -m ingot_auth` runs the addon on its own, the prefix `INGOT`, the
  storage in memory.

## The domains

- `contexts/`: the contexts of the flows, `BaseAuthContext`, a unit of
  attributes in the slot `context` of a flow, taking the values of a
  request by their sources, the client's of a consent, the transport's;
  `contexts/attrs/` the attributes of the auth, the device, the locale, the
  IP; the containers of the flows in `sign_up/contexts.py`,
  `sign_in/contexts.py`; each step of a flow the event `AuthStepped`,
  `methods/events.py`, to the listeners `ev_stepped` of the flow.
- `attrs/`: the base of the attributes, `BaseAuthAttrUnit`, a unit bound by
  a slot where it is used, its full name its domain, its value a scalar of
  the kind of the parameter of its class, its purpose, its check; the
  message of a value, `AttrValue`, in `api/attrs/v1/`.
- `profiles/`: the profile of the caller, as its client sees it, and its
  hash, `hashes.py`; `attrs/`, the attributes of a profile,
  `BaseAuthProfileAttrUnit`, each its flags, operations, policies and
  event, its value in the document of the profile, the catalogue the name
  to show, `display_name.py`.
- `sessions/`: a session is kept by the hash of its token. Strategies in
  slots, none by default:
  - `lifetime`: sliding, fixed or both; the time seen written once an
    interval;
  - `limit`: over `AUTH_SESSIONS_MAX` a sign-in evicts or is refused.

  A user lists and revokes its own by the flags `auth.grp_signed_in`
  grants; a closed session is kept, the record of the sign-ins an operator
  reads, moved into the archive of the closed sessions, a slice at a time,
  `slices.py`, `auth.sessions.slices`. `authenticate()` turns a token into an `AuthCaller`; the session
  and the caller are cached apart, the caller by the digest of the groups
  too, forgotten by `forget_callers()` on a change of the memberships or of
  the step-up of the profile. A caller carries `profile_hash`, which the
  transports tell in every reply.
- `access/`: `groups/`, entities in slots `grp_*` of the units of their
  domains (`AuthGroupsOwner`), found by a walk from the project down the
  owners by `AuthGroupsUnit`, each named by its full name
  (`auth.sessions.grp_admins`), granting by a hook; `members/`, the
  memberships in the storage; `AuthGroupsGrants`, the permissions of a user
  from its groups. Of the core: `auth.grp_signed_in`, every signed-in user,
  none stored; `auth.grp_system`, the caller of the auth.
- `activities/`: the activity log of ADR 0015; a change of state is recorded
  by its operation in its transaction by `record()`; the strategy of a
  failure in the slot `failure`, strict or swallow, none by default; read by
  `auth.activities.grp_auditors`, a slice at a time; `slices.py`,
  `auth.activities.slices`, the list of its slices, on `slices/`, the base
  of the unit of the slices of an archive, `BaseAuthSlicesUnit`, its domain
  of permissions its own.
- `metadata/`: what the clients of a subdomain need to know, of the sessions
  what is the client's.
- `step_up/`: the step-up of a protected operation, RFC 9470.
  - `AuthStepUpUnit`, the container: the guard of the project in its slot
    `default`, `AuthOpenGuard` by default, the exceptions in slots of
    their own; the kinds of the project, its slots of verifiers, by the
    types of their proofs, `get_verifiers()`, `get_verifier()`; no logic
    of a check.
  - `guards.py`: the strategies, `BaseAuthProofGuard` passing the root
    alone; `AuthOpenGuard` checks nothing, `AuthEveryCallGuard`
    takes the verifier of the type of the proof at once, a call that does
    not fit refused, no other kind asked.
  - `verifiers/`: the adapters of the units where the secrets live, a
    module a kind, its proof beside it: `base.py`,
    `BaseAuthProofVerifier`; `password.py`, `AuthPasswordVerifier` of
    `auth.methods.password`.
  - `pin/`: the PIN, a kind born of the step-up, its unit its verifier,
    `AuthPinUnit`, taken by a project in a slot; its policies, its
    operations, its lock, its secret in the storage `pins` of the
    profiles; its commands in `cli/step_up/`, joined by the project.
  - `guards.py` also has `AuthSignInGuard`, `auth.step_up.setup`, the
    setup of a kind by a fresh sign-in, the opening of the session.
  - `operations.py`: `BaseAuthProvedOperation`, a wrapper of an operation
    as it is, created at its place, proved by the guard of its hook
    `_get_proof_guard()`; the setup of the PIN is such a wrapper,
    `AuthProvedSetOwnPinOperation`.
  - Its contract, `api/step_up/`: `Proof`, a field of the request of a
    protected operation, mapped to the dataclasses of the kinds there, the
    one place that knows their names; the part `step_up` of the metadata
    and of the own profile, its kinds, the lengths of the PIN and the kinds
    locked; `api/step_up/pin/`, the service of the PIN, bound by the
    transports in their `step_up`; the statuses `PROOF_*` in `api/errors.py`.

## The methods and the flows

- `methods/`: the methods of signing up and in, units in slots of
  `AuthMethodsUnit`, a subpackage a method (`nickname/`, `email_code/`),
  none bound until an application declares its slot.
  - A flow goes in steps kept by attempts; the state of a step is plain
    values by `_dump_state()`/`_load_state()`, for a cache out of the
    process.
  - A method names the kind of the identifier it verifies
    (`IDENTIFIER_KIND`); an identity `(kind, value)` is bound to one profile
    whatever the method.
  - Its permissions: a domain a method, a flag a flow by a hook
    (`_get_<flow>_permissions`), given by the toggles.
  - Its policies: slots `policies_<flow>_<field>`, each a `Factories` of
    ingots typed by its parameters, run all together (`run_all_in_group`);
    `policies_<field>`, `AuthGivenPolicies`, in every flow before a value is
    normalized.
  - A method of the catalogue is whole, with a plain default for what it
    sends, so that an application plugs only the backends.
- `methods/password/`: the password of the profile, the slot `password` of
  the methods, not a method. Its hash is the secret of the uid
  (`storages/profiles/secrets.py`). `policies_set` checks a new one, the
  length of OWASP by default (`AuthPasswordLengthPolicy`); `AuthPwnedPolicy`
  of `contrib/policies/` refuses a leaked one. `op_change_own` changes it, the old
  one given, the other sessions closed, then publishes `ev_changed`.
- `policies/`: rules a value is checked against, each an operation taking a
  part of its parameters by a protocol, raising `AuthPolicyViolationError`
  with its name, configured by the `CONFIG` of its class.
- `sign_up/`, `sign_in/`: the flows over `methods/operations.py`. The
  sign-up opens by its toggle, `AUTH_SIGN_UP_ENABLED`; the sign-in opens a
  session, its replies held by the strategy in its slot `timing`, none by
  default. `sign_out/` closes the session of the caller.

## The events

A domain publishes its events by slots `ev_*`, a `Factories` of
subscribers, through `project.events` of ingots, after the change: the
transaction of the storage holds them till it commits and drops them on a
rollback. The mail of the core is the default subscriber.

## The backends

The core holds the facades, `contrib/` their implementations:

- `storages/`: the interfaces a backend implements, what they keep and
  raise, depending on no other part of the auth, laid out by the subdomains;
  `AuthStorage` with the transactions of a backend over all its storages,
  the slices of its archives cut before one begins; `archive/`, an archive,
  `BaseAuthArchiveStorage`, the records in slices of time, its slicing a
  strategy in its slot, the activity log one.
- `callers.py`: the caller signed in, `AuthCaller`, and `get_signed_in()`,
  what an operation on the caller's own takes it by; it imports no other
  part.
- `caches/`: the same for what lives minutes, the attempts, the sessions and
  their callers; `AuthCache` the facade, depending on the storages
  and `callers.py` alone.
- `dispatchers.py`: operations run in the background, `BaseAuthDispatcher`
  the facade; the mail of a method is a `Mail` of ingot-mail, sent by an
  operation of the dispatcher by the mailer of the project.
- `contrib/`: `storages/<backend>/` (`memory`, `mongodb`),
  `caches/<backend>/` (`memory`, `redis`), `dispatchers/<backend>/`,
  `transports/<addon>/` (`grpcio`, `starlette`), `policies/`, `otel/`: the
  operations with a `method` and the classes of the slots declaring them,
  telling it to ingot-otel; the core imports none of it.

## The API

`api/` holds the contract of gRPC and the business layer of the transports,
protobuf alone (ADRs 0009, 0011, 0013):

- a file per service at the path of its package, the tree that of the
  subdomains of the core: `api/access/groups/v1/groups.proto` for
  `ingot_auth.api.access.groups.v1`;
- the RPCs of a service as mixins in the `rpcs.py` next to its `v1/`
  (`rpc_*`, a call told by `BaseAuthRpcContext`), all exported by
  `ingot_auth.api`;
- the statuses of the errors in `api/errors.py`;
- what a step asks for, `Challenge`, in `api/methods/v1/`; the results and
  the answers of the flows in `api/sign_up/v1/`, `api/sign_in/v1/`.

`contrib/transports/grpcio/` mixes the RPCs into its servicers,
`contrib/transports/starlette/` into the endpoints ingot-starlette
transcodes to JSON, no grpcio.

## Tests and examples

- `testing/contracts/`: the guarantees of the addon as tests a consumer runs
  (ADR 0005).
- `examples/game`, `examples/web`: the stacks of the extras `game` and
  `web`, run by their scenarios; `perf/game` loads the game at the cut of a
  release.
