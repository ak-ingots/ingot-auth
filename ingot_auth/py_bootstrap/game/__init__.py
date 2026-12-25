"""The starter of a game: the auth over gRPC on MongoDB, Redis and SMTP, a
project over `ingots/project`."""

__all__ = ("DESCRIPTION", "INCLUDES", "NEXT_STEPS", "Params")

from py_bootstrap import params

DESCRIPTION = (
    "A game with the auth over gRPC, on MongoDB, Redis and SMTP: the project, "
    "its auth preset, the gRPC, mail and command line units, an entry point "
    "and a test; with no name, a flat application"
)

INCLUDES = ["ingots/project"]

NEXT_STEPS = """
Install the stack, `ingot-auth[game]` (the extras of gRPC, MongoDB and
Redis, the mailer of SMTP), and add an `__init__.py` to each package of the
destination that has none.

The project reads, with the prefix of its configs (`APP` of a flat
application), `<PREFIX>_MONGODB_DEFAULT_HOST`, `<PREFIX>_REDIS_DEFAULT_HOST`
and `<PREFIX>_MAIL_FROM`, `<PREFIX>_MAIL_SMTP_HOST`, `<PREFIX>_MAIL_SMTP_PORT`,
`<PREFIX>_MAIL_SMTP_TLS`; `@RUN_COMMAND@ settings list` prints them all. The
game needs MongoDB (a replica set, for the transactions), Redis and an SMTP
server to run; the commands of the project that read settings only do not.

The auth of the game is its file `auth.py`: the storage, the cache, the
sign-up and sign-in by a nickname and a password or the code of an email,
the display name of the profile, the sessions, the step-up asked on every
call; it is yours, edit it. The server of the players is the component
`grpc.servers.default`, on `GRPC_DEFAULT_PORT`; serve it with

    @RUN_COMMAND@ components run-forever --component grpc.servers.default

and `@RUN_COMMAND@ auth ...` is the operator's.
"""


class Params(params.Params):
    """Everything comes from `ingots/project`."""
