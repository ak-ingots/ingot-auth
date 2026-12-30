# Step-up

Some operations ask more than a session: that the one who sends the call is
the user still, here and now, a payment, a dangerous action of an admin.
This is the step-up of
[RFC 9470](https://www.rfc-editor.org/rfc/rfc9470): the assurance of a
signed-in user raised for one call by a proof given with it. Not identity
proofing, the documents of a person, nor a proof of work against the bots.

## A protected operation

An operation is protected by a wrapper, a `BaseAuthProvedOperation`: an
operation as it is stays, its body unmoved, and the wrapper takes its
parameters extended by the field `proof`. The guard proves the call, then
the wrapped runs, created at the place of the wrapper, so that its
permissions and its body are those it had; the unit declares the wrapper
alone, whatever runs it.

```python
class PayOperation(BaseOperation[PayParameters, Receipt]):  # as it was
    ...


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ProvedPayParameters(PayParameters):
    proof: AuthProof | None = None


class ProvedPayOperation(BaseAuthProvedOperation[ProvedPayParameters, Receipt]):
    @t.override
    def _get_wrapped_cls(self) -> type[PayOperation]:
        return PayOperation


class ShopUnit(Unit):
    op_pay = Factory(ProvedPayOperation)
```

mypy checks the wrapped: of the parameters the wrapper extends, the type
of the parameters of an operation contravariant, and of the same result.

## How the project proves its calls

In one place, a subclass of `AuthStepUpUnit`: the guard in its slot
`default`, and the kinds of a proof, its slots of verifiers, in the order
of preference, `password` by default; a kind more is a slot more, which
the metadata tells at once.

```python
class AppStepUpUnit(AuthStepUpUnit):
    default = Slot(AuthEveryCallGuard)
    pin = Slot(AppPinVerifier)


class AppAuthUnit(AuthUnit):
    step_up = Slot(AppStepUpUnit)
```

The guards of the core:

- `AuthOpenGuard`, the default: nothing asked, whatever is given;
- `AuthEveryCallGuard`: a proof with every call.

The root proves nothing: who runs as it holds the application already. Any
other caller does, `auth.system` too, that of a call with no token.

An operation proved otherwise takes another guard of `auth.step_up` by its
hook `_get_proof_guard()`: an exception declared in a slot of its own
there, so that every guard of the project is in one place, and seen in the
code of the operation.

```python
class AppPasswordGuard(AuthEveryCallGuard):
    @t.override
    def _get_proof_types(self) -> tuple[type[AuthProof], ...]:
        return (AuthPasswordProof,)


class AppStepUpUnit(AuthStepUpUnit):
    default = Slot(AuthEveryCallGuard)
    by_password = Slot(AppPasswordGuard)


class AppProvedDeletePageOperation(ProvedDeletePageOperation):
    project: "AppProject"

    @t.override
    def _get_proof_guard(self) -> BaseAuthProofGuard:
        return self.project.auth.step_up.by_password
```

## The answers

None is a failure: each tells that the operation did not run, and what it
needs; the session stays.

| Error | What it tells | The client |
|---|---|---|
| `AuthProofRequiredError` | no proof, or of a kind not accepted; `accepted`, the kinds of the guard of the operation | asks one of them the user has set up, sends the same call with it |
| `AuthProofNotConfiguredError` | a proof of a kind the caller has not set up; `kind` | reads the profile again, leads the user to set one up |
| `AuthProofRefusedError` | a wrong proof | asks again |

What the caller has set up is the client's to know, by the profile, and
what the project accepts by the metadata: the server answers a call that
does not fit, and asks none of the other kinds.

## The client

A client knows what to ask from three places, so that the call goes once:

1. the metadata, `GetMetadata`, its `step_up.kinds`: the kinds of the
   project, named as the fields of the `oneof` of
   `ingot_auth.api.step_up.v1.Proof`, the first the default, whatever the
   guard of the project;
2. the own profile, `GetOwnProfile`, its `step_up.kinds`: those the user has
   set up, part of the hash of the profile every reply tells;
3. the request of the operation: protected when it has the field `proof`.

It asks the user for one the profile has, with the form; with none, it
leads the user to set one up. The answers are statuses of
`PERMISSION_DENIED`, 403 over HTTP, the reason telling which,
`PROOF_REQUIRED` with `accepted`, `PROOF_NOT_CONFIGURED` with `kind`,
`PROOF_REFUSED`, in the metadata of their `ErrorInfo`.

The setup of a kind is protected, `SetOwnPin`: proved as the guard
`auth.step_up.setup` says, nothing asked in the minutes after a sign-in by
default; on the command line of the container an operation runs as the
root, who proves nothing.

## The kinds

A kind of a proof is a dataclass a client gives, a subclass of `AuthProof`,
and its verifier, a `BaseAuthProofVerifier` in a slot of `auth.step_up`:
an adapter of the unit where its secret lives, which knows nothing of the
step-up. The core has the password, `AuthPasswordProof`, verified by
`AuthPasswordVerifier` as a sign-in verifies it, by
`auth.methods.password`. The design of
the step-up, its kinds to come, is in
[the meta repository](https://github.com/ak-ingots/ingots-libs/blob/main/docs/design/auth/step-up.md).

## The PIN

A second secret of the profile, short, digits, a kind born of the step-up:
its unit is its verifier too, `AuthPinUnit`. A project takes it in a slot
of its step-up, the core declaring none, and its commands with it:

```python
class AppStepUpUnit(AuthStepUpUnit):
    default = Slot(AuthEveryCallGuard)
    pin = Slot(AuthPinUnit)


class AppAuthCommandsUnit(AuthCommandsUnit):
    step_up = Slot(AuthStepUpCommandsUnit)  # auth step-up pin reset <uid>
```

- Digits alone, 4 to 8, its group `policies_set`; a PIN out of it refused
  by `AuthPinInvalidError`, the policies named.
- Hashed by the hasher of its slot `hasher`, scrypt of the password by
  default, salted and costly: four digits are tried in no time once a hash
  leaks. A hasher replaced verifies the old hashes no more: their users set
  their PINs again.
- Its setup, `op_set_own`, proved by `auth.step_up.setup`,
  `AuthSignInGuard`: within `AUTH_STEP_UP_SIGN_IN_SECONDS` of the sign-in,
  else a proof the profile has; with none given, `AuthSignInRequiredError`,
  the user signs in again. So a stolen token sets up no PIN of its own.
- Changed by the old one, `op_change_own`, deleted by itself,
  `op_delete_own`; reset by an operator, `op_reset`, the flag `CAN_RESET`.
- Locked after `AUTH_STEP_UP_PIN_MAX_FAILURES` wrong in a row, 5, counted by
  the profile in the storage, `pins` of the profiles: a proof by it refused
  by `AuthProofLockedError`, right or not, till the user sets it again.
  A PIN counts before it is checked, so that many sent at once try no more
  than what is left of the limit. Right ones at once, over it, are refused as
  locked too, for a moment: the profile tells a PIN that stays `locked`.
  Never prove by it inside a transaction of your own: its rollback would undo
  the count.
- `auth.grp_signed_in` grants the management of the own PIN, as the kinds
  of the project tell it, `get_signed_in_permissions()`.
- Its changes are recorded in the activity log, under `auth.step_up.pin`.

Over the transports, the service `Pin` of `ingot_auth.api.step_up.pin.v1`,
bound by `AuthGrpcPinBinding`, served over HTTP by
`AuthStarletteOwnPinEndpoint` but its reset: `SetOwnPin`, its `proof` past
the minutes after the sign-in, `ChangeOwnPin`, `DeleteOwnPin`, `ResetPin`.
The metadata tells the kind `pin` with its lengths, `pin.min_length` and
`pin.max_length`, so that a form checks before the call; the own profile
tells it set up, and `locked`, so that the client leads to set it again.
The statuses: `PROOF_LOCKED` with `kind`, `SIGN_IN_REQUIRED`, both
`PERMISSION_DENIED`, the session kept; `PIN_INVALID`, `INVALID_ARGUMENT`,
with `policies`.
