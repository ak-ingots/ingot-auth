# Methods

The methods of signing up and in are slots of the methods of the auth,
named by their slots. The addon comes with a catalogue of them, none bound
until the application declares its slot: a nickname and a password,

```python
from ingot_auth.methods.nickname import AuthNicknameMethod


class AppMethods(AuthMethodsUnit):
    nickname = Slot(AuthNicknameMethod)
```

## Policies

A nickname, an email and a password are checked as given first, in every flow,
by the groups `policies_nickname` and `policies_email` of their methods and
`policies_given` of the password: their length, 100, 254 and 1024 characters
at most, as to normalize a huge value holds the server for seconds. An
application gives its own in a subclass; nothing stricter than a length goes
there, or who signed up before it signs in no more.

The nickname of a sign-up is checked by the group of the policies of the
method, its slot `policies_sign_up_nickname`, the password by that of the
password, which is of the profile, one whatever identifier it signs in by:
`policies_set` of `AuthPassword`, the slot `password` of the methods. The
first is empty unless the application gives policies to it in a subclass;
the second holds the length of [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html),
`AuthPasswordLengthPolicy`, 15 characters at least, 128 at most, a longer
password refused, never cut, unless the application gives its own. Each
policy is an operation, run together, so that a client learns every policy
broken at once; no rule of composition, digits, cases, symbols, as OWASP and
NIST advise. How the password is hashed is the strategy of its slot
`hasher_default`, none by default, as every strategy:

```python
class AppPasswordLength(AuthPasswordLengthPolicy):
    # 8 at least will do with a second factor
    CONFIG = AuthLengthConfig(min=8, max=128)


class AppPassword(AuthPassword):
    # a new password, by any method: of the length, and not leaked
    policies_set = AuthPasswordSetPolicies(AppPasswordLength, AuthPwnedPolicy)
    hasher_default = Slot(AuthScryptPasswordHasher)


class AppMethods(AuthMethodsUnit):
    nickname = Slot(AuthNicknameMethod)
    password = Slot(AppPassword)
```

`AuthPwnedPolicy`, of `ingot_auth.contrib.policies`, refuses a password
leaked, by the range of [Pwned Passwords](https://haveibeenpwned.com/API/v3#PwnedPasswords):
the first five characters of its SHA-1 alone go over the network, padded,
the rest compared here. It needs nothing beyond the standard library, but a
call to a service of others, so the application takes it itself. Its
`CONFIG`, `AuthPwnedConfig`, tells the service, its timeout, how many leaks
refuse a password, and what to do when the service does not answer, or
answers broken: let the password through, a warning logged, by default, as
OWASP has it, or refuse it by the policy `pwned_unchecked`.

The hashers are those of the standard library, entities extending
`BaseAuthPasswordHasher`, each of one algorithm. `AuthScryptPasswordHasher`
is scrypt with the parameters of
[OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html),
`N = 2 ** 17`, `r = 8`, `p = 1`: 128 MiB and about a second of a core a
hash, memory-hard, so dear on a GPU too; `AuthPbkdf2PasswordHasher`, PBKDF2
with HMAC-SHA256 and 600 000 iterations, is approved by FIPS but cheap on a
GPU, for where FIPS is required.

A hash keeps its algorithm and its cost, and `AuthPassword` verifies it by
the hasher of its slots `hasher_*` of that algorithm, `hasher_scrypt` and
`hasher_pbkdf2` here: another default, or another cost, keeps the passwords
set before, and a sign-in that verified one of another algorithm or cost
hashes it again by the default. A hasher of another library comes in a slot
of its own, `hasher_argon2`, say.

The cost is of the class of the hasher, the highest of OWASP by default,
another by a subclass. OWASP gives settings of scrypt of a like defence,
less memory paid by more parallelism:

| `SCRYPT_LOG_N` | `SCRYPT_P` | Memory a hash | CPU a hash, measured |
|---|---|---|---|
| 17 | 1 | 128 MiB | 1, the default |
| 16 | 2 | 64 MiB | 0.85–0.9 |
| 15 | 3 | 32 MiB | 0.55–0.6 |
| 14 | 5 | 16 MiB | 0.45 |
| 13 | 10 | 8 MiB | |

The CPU is that of a sign-in under the load of the game on a Ryzen 5 5500U,
its cache of 8 MiB: a smaller table fits the caches better, so it is
cheaper than its arithmetic says, by how much depending on the server.
Measure on yours, under the load, before the cost changes, and again before
the servers do:

```python
from ingot_auth.methods.password import AuthScryptPasswordHasher


class AppPasswordHasher(AuthScryptPasswordHasher):
    # 16 MiB a hash, a half of the CPU on our servers, OWASP still
    SCRYPT_LOG_N = 14
    SCRYPT_P = 5


class AppPassword(AuthPassword):
    hasher_default = Slot(AppPasswordHasher)
```

A setting below these is cheaper still, `SCRYPT_LOG_N = 14` with
`SCRYPT_P = 1` a tenth of the default, but below the minimum of OWASP: a
cheap hash pays for itself the day the storage leaks, the passwords of its
users, used elsewhere too, found the sooner. And a dear one makes every
sign-in a second of a core: a sign-in is to be limited either way.

## The change of a password

A signed-in user changes its password in its session, the old one given,
`Password.ChangeOwnPassword` of `ingot_auth.api.methods.password.v1`, `POST
/v1/ownPassword:change` over HTTP, whose binding and endpoint are
`AuthGrpcPasswordBinding` and `AuthStarlettePasswordEndpoint`;
`auth.grp_signed_in` grants it, `CAN_CHANGE_OWN` of `auth.methods.password`.

- The old password is verified at the change itself: a wrong one, or a
  profile of none, is `PERMISSION_DENIED` of the reason `PASSWORD_REFUSED`,
  not a session gone, so that a client does not sign its user out.
- The new one is checked by `policies_change`, the classes of
  `policies_set` by default: a subclass changing one changes the other.
- The new hash is written on the condition that the hash read is still
  there: of two changes at once, one wins, the other is refused.
- The other sessions of the profile are closed, this one kept, as after a
  stolen password the thief's are the others; the change and the closes
  are recorded in the activity log, by the user.
- A sign-in by the old password at the same time leaves no session: it is
  refused, or the change closes its session. A method of an application that verifies a
  password by `match()` gets this too, giving the secret as `verified_by`
  of its `AuthVerified`; one of several steps keeps it in its state till
  then.

Once done, the change is the event `AuthPasswordChanged`, of the slot
`ev_changed` of the password, published by the
[events of ingots](https://ingots.readthedocs.io/en/latest/defaults/events.html)
after the commit: its subscribers react to it in the background, and none
fails the change. The core declares one, `AuthMailPasswordChangedOperation`,
a mail to every email of the profile telling when, and what to do if it
was not the user; a profile with no email gets none. The application words the mail by
`_build_changed_mail()`, adds its own subscribers, or drops the mail, by
declaring the slot again:

```python
class AppPasswordChangedAudit(BaseOperation[AuthPasswordChanged, None]):
    ...


class AppPassword(AuthPassword):
    ev_changed = Factories[BaseOperation[AuthPasswordChanged, None]](
        *AuthPassword.ev_changed.classes, AppPasswordChangedAudit
    )

    @t.override
    def _build_changed_mail(self, event: AuthPasswordChanged, to: str) -> Mail:
        return Mail(to=(to,), subject="The Game: your password was changed", ...)
```

## Identifiers

An identifier is bound to a profile once, whatever method verifies it: a
method names the kind of its identifier, `nickname`, `email`. An email and
a code sent to it comes too, of two steps, `AuthEmailCodeMethod`, whole as
every method of the catalogue is: the application declares it and plugs a
mailer into its project ({doc}`../contrib/mailers`), nothing more.

```python
from ingot_auth.methods.email_code import AuthEmailCodeMethod


class AppMethods(AuthMethodsUnit):
    email_code = Slot(AuthEmailCodeMethod)
```

Its email is checked on a sign-up by its group `policies_sign_up_email`, in
every flow by `policies_email`.
A start replies at once and the mail goes in the background, its
operations run by the dispatcher of the auth
({doc}`../contrib/dispatchers`): an email bound and one not bound reply in
the same time, and the client shows the form of the code without waiting
for the mail. A sign-in sends nothing to an email bound to no profile,
asking for the code all the same, no code then good; to the email of a
profile that may not sign in by the method, it sends the word that the way
is closed in place of the code, so that who owns the email learns it and
who does not learns nothing.

The mail is a plain text in English. A subclass changes it, its words,
its language, a template, by the hooks that build it:

```python
class AppEmailCodeMethod(AuthEmailCodeMethod):
    @t.override
    def _build_code_mail(self, email: str, code: str) -> Mail:
        return Mail(to=(email,), subject="Votre code", text=f"Code : {code}")
```

## Toggles and permissions

A method bound binds its configs too: the toggles of its flows, on by
default, which the application mixes into its configs. A toggle closes a
flow in an environment, and the metadata lists the methods with their
flows open or closed:

```python
class AppConfigs(AuthNicknameConfigs, AuthEmailCodeConfigs, AuthConfigs):
    AUTH_SIGN_UP_NICKNAME_ENABLED = BoolConfig(False)  # by invitation only
```

The sign-up has a toggle of its own, `AUTH_SIGN_UP_ENABLED`, on by
default, of every method: off, it closes the sign-up of each method too,
and the metadata lists them closed. The sign-in has none: what limits it
comes later, as a strategy.

The flows of a method are permissions too, a domain a method,
`AuthNicknameMethod.Flags` of `auth.methods.nickname`, a flag a flow: a
sign-up by a method needs its `CAN_SIGN_UP` besides the `CAN_SIGN_UP` of
the sign-up, and the toggles give the caller of the auth the flags of the
flows open, so that a flow closed is refused as any operation the caller
may not run. The caller of the auth is `auth.system`, with what the group
`auth.grp_system` of the core grants ({doc}`access`): what the units of the
auth give anyone, the flags of the flows and of the methods open and the
reading of the metadata. A transport runs a call bearing no token for it:

```python
caller = project.auth.get_caller()
```

An application grants it more, or less, by its own class of the group in
the slot `grp_system` of its auth, `super()` first: the metadata closed,
for one,

```python
class AppSystemGroup(AuthSystemGroup):
    @t.override
    def _get_permissions(self) -> Permissions:
        metadata = self.project.auth.metadata.permissions
        return super()._get_permissions() - metadata(metadata.flags.CAN_READ)


class AppAuthUnit(AuthUnit):
    grp_system = Slot(AppSystemGroup)
```
