"""The starter of a site: the auth over HTTP and JSON on MongoDB, Redis and
SMTP, a project over `ingots/project`."""

__all__ = ("DESCRIPTION", "INCLUDES", "NEXT_STEPS", "Params")

from py_bootstrap import params

DESCRIPTION = (
    "A site with the auth over HTTP and JSON, on MongoDB, Redis and SMTP: the "
    "project, its auth preset, the Starlette and mail units, an ASGI "
    "application, an entry point and a test; with no name, a flat application"
)

INCLUDES = ["ingots/project"]

NEXT_STEPS = """
Install the stack, `ingot-auth[web]` (the extras of Starlette, MongoDB and
Redis, the mailer of SMTP, uvicorn), and add an `__init__.py` to each
package of the destination that has none.

The project reads, with the prefix of its configs (`APP` of a flat
application), `<PREFIX>_MONGODB_DEFAULT_HOST`, `<PREFIX>_REDIS_DEFAULT_HOST`
and `<PREFIX>_MAIL_FROM`, `<PREFIX>_MAIL_SMTP_HOST`, `<PREFIX>_MAIL_SMTP_PORT`,
`<PREFIX>_MAIL_SMTP_TLS`; `@RUN_COMMAND@ settings list` prints them all. The
site needs MongoDB (a replica set, for the transactions), Redis and an SMTP
server to run; the commands of the project that read settings only do not.

The auth of the site is its file `auth.py`: the storage, the cache, the
sign-up and sign-in by the code of an email, the sessions, the PIN of the
step-up; it is yours, edit it. The API of the auth is served at `/api/auth`
by the file `starlette.py`. Serve the site from the root of the destination,
as `uvicorn asgi:app` of a flat application, and of a package with its path,
`uvicorn shop.demo_shop.asgi:app`.
"""


class Params(params.Params):
    """Everything comes from `ingots/project`."""
