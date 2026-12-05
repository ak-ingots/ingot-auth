"""The base of the endpoints of the auth over HTTP."""

__all__ = (
    "PROFILE_HASH_STATE",
    "BaseAuthStarletteEndpoint",
    "StarletteAuthRpcContext",
)

import typing as t

from ingot_starlette.contrib.protobuf import BaseStarletteProtobufEndpoint

from ingot_auth.api import BaseAuthRpcContext

if t.TYPE_CHECKING:
    from starlette.requests import Request

    from ingot_auth.attrs import AuthAttrValue
    from ingot_auth.project import AuthProject

# the key of the state of a request telling the hash of the profile of its
# caller, which AuthStarletteProfileHashMiddleware tells in the response
PROFILE_HASH_STATE: t.Final = "ingot_auth_profile_hash"


class StarletteAuthRpcContext(BaseAuthRpcContext):
    """
    A request of HTTP as the RPCs of the auth see it: its headers, the IP of
    its client, the forwarded one behind a proxy as the server tells it,
    ``uvicorn --proxy-headers``, the hash of the profile in its state, for
    the middleware to tell it.
    """

    def __init__(self, request: "Request") -> None:
        self._request = request

    @t.override
    def get_metadata(self, key: str) -> str | None:
        return self._request.headers.get(key)

    @t.override
    def get_transport_values(self) -> "dict[str, AuthAttrValue]":
        client = self._request.client
        return {} if client is None else {"ip": client.host}

    @t.override
    def set_profile_hash(self, profile_hash: str) -> None:
        self._request.scope.setdefault("state", {})[PROFILE_HASH_STATE] = profile_hash


class BaseAuthStarletteEndpoint(BaseStarletteProtobufEndpoint):
    """
    An endpoint of the auth over HTTP: the RPCs of a mixin of the contract,
    transcoded by the annotations ``google.api.http`` of their methods, each
    handler adapting its request to the context of the RPC by
    :meth:`get_rpc_context`.
    """

    project: "AuthProject"

    @t.final
    def get_rpc_context(self, request: "Request") -> StarletteAuthRpcContext:
        """The context of a request, as the RPCs of the auth see it."""
        return StarletteAuthRpcContext(request)
