"""The base of the RPCs of the auth, of no transport."""

__all__ = (
    "PROFILE_HASH_KEY",
    "AuthRpc",
    "AuthSessionRpc",
    "parse_bearer_token",
)

import typing as t

from ingot_auth.callers import AuthCaller

if t.TYPE_CHECKING:
    from ingots.defaults.operations import BaseOperation, Caller
    from ingots.puer import BoundFactory

    from ingot_auth.project import AuthProject

    from .context import BaseAuthRpcContext

# the key telling the hash of the profile of the caller in a reply, one for
# every transport, a trailing key of gRPC, a header of HTTP: lowercase with
# hyphens, as gRPC takes no other key, and no X- (RFC 6648)
PROFILE_HASH_KEY: t.Final = "ingot-auth-user-profile-hash"


class AuthRpc:
    """
    The RPCs of a service of the auth, of no transport, mixed into the
    servicer of gRPC and the endpoint of HTTP alike: an RPC turns its
    request, a message, into the parameters of an operation and the result
    into its reply, nothing else. The operation runs by
    :meth:`rpc_run_operation` for the caller :meth:`rpc_authenticate` tells, by
    the hook :meth:`_rpc_authenticate`: that of the auth, ``auth.system``,
    here, whatever the call bears, what is open to anyone, the metadata, the
    flows.
    """

    project: "AuthProject"

    @t.final
    async def rpc_run_operation[ParametersType, ResultType](
        self,
        factory: "BoundFactory[BaseOperation[ParametersType, ResultType]]",
        parameters: ParametersType,
        context: "BaseAuthRpcContext",
    ) -> ResultType:
        """Runs an operation for the caller of a call."""
        operations_unit = self.project.operations
        metadata = operations_unit.create_metadata(
            caller=await self.rpc_authenticate(context)
        )
        return await operations_unit.runner.run(factory, parameters, metadata)

    @t.final
    async def rpc_authenticate(self, context: "BaseAuthRpcContext") -> "Caller":
        """
        Authenticates a call: its caller, the hash of the profile of one signed
        in told in the reply.
        """
        caller = await self._rpc_authenticate(context)
        if isinstance(caller, AuthCaller):
            context.set_profile_hash(caller.profile_hash)
        return caller

    async def _rpc_authenticate(self, context: "BaseAuthRpcContext") -> "Caller":
        """The caller of a call, by what it bears: ``auth.system`` here."""
        return self.project.auth.get_caller()


class AuthSessionRpc(AuthRpc):
    """
    The RPCs of a service of the signed-in callers: the caller of a call is
    that of the session of its token, ``Bearer <token>`` in the key
    ``authorization``, or with no token ``auth.system``; every reply to one
    tells the hash of its profile, ``PROFILE_HASH_KEY``; a reply refused tells
    it not, the refusal itself telling the client to ask again.
    """

    @t.override
    async def _rpc_authenticate(self, context: "BaseAuthRpcContext") -> "Caller":
        """
        :raises AuthSessionNotFoundError: no open session has the token.
        :raises AuthSessionExpiredError: its session expired, closed now.
        """
        # the one way a call bears its credential for now, Bearer; it moves
        # into a strategy in a slot later (a cookie, mTLS, an API key...), for
        # an application to pick one or write its own, which until then
        # overrides this hook
        token = parse_bearer_token(context.get_metadata("authorization"))
        if token is None:
            return await super()._rpc_authenticate(context)
        return await self.project.auth.sessions.authenticate(token)


def parse_bearer_token(authorization: str | None) -> str | None:
    """
    The token of a value of ``authorization``, of the scheme ``Bearer`` in
    any case (RFC 6750), ``None`` without one: a value of another scheme
    tells no token either.
    """
    if authorization is None:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        return token.strip()
    return None
