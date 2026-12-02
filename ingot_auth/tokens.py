"""
What a client keeps and sends back to be routed: the token of a session,
the uid of an attempt of a flow, ``<version>.<region>.<secret>``. The
region is of the process that made it, ``AUTH_REGION``, so that a gateway
routes a request to it by :func:`get_token_region`, never by a search of
the databases (ADR 0021); the secret is the proof, the region a hint: one
changed by a client finds nothing there, refused as any token unknown.

The format is a contract with the layer of routing, which no type checker
holds: changed by a new version alone, as a change without one signs every
user out.
"""

__all__ = ("TOKEN_VERSION", "build_token", "get_token_region")

import secrets
import typing as t

TOKEN_VERSION: t.Final = "1"


def build_token(region: str) -> str:
    """A new token of a region: 256 random bits, of the characters of URLs."""
    return f"{TOKEN_VERSION}.{region}.{secrets.token_urlsafe(32)}"


def get_token_region(token: str) -> str | None:
    """The region of a token of this version, ``None`` of another or none."""
    version, _, rest = token.partition(".")
    region, dot, secret = rest.partition(".")
    if version != TOKEN_VERSION or not dot or not region or not secret:
        return None
    return region
