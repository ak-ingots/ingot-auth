# Telemetry

The operations of the auth are measured and traced by
[ingot-otel](https://github.com/ak-ingots/ingot-otel) as any others: an
application joins `OTelProject`, nothing of the auth changes.

With the extra `ingot-auth[otel]` four of them tell the method of their flow
too: the start of a sign-in and of a sign-up, the sending of a code and of a
denial by mail. It is the attribute `method` of their span and of their
duration, `nickname` or `email_code`; any other name is `other`, a method of
the application as well as one a client makes up. No email, code or uid is
told. The name and the class told of an operation stay those of the core; one of
the application extending it is told by its own class.

The classes of `ingot_auth.contrib.otel` go in the slots of the application, in
place of those of the core or among the bases of its own; a unit with an
`op_start` of its own has that operation extend the one of the contrib:

```python
from ingot_auth.contrib.otel import (
    AuthOTelEmailCodeMethod,
    AuthOTelSignInUnit,
    AuthOTelSignUpUnit,
)


class AppMethodsUnit(AuthMethodsUnit):
    email_code = Slot(AuthOTelEmailCodeMethod)


class AppSignInUnit(AuthOTelSignInUnit):
    timing = Slot(AuthFloorTiming)


class AppAuthUnit(AuthUnit):
    methods = Slot(AppMethodsUnit)
    sign_in = Slot(AppSignInUnit)
    sign_up = Slot(AuthOTelSignUpUnit)
```

The duration of a sign-in holds the floor of its timing: it tells how long the
client waited, not how long the work took.
