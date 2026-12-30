"""The RPCs of the password of the profile of the caller."""

__all__ = ("AuthPasswordRpc",)

import typing as t

from ingot_auth.methods.password import AuthChangeOwnPasswordParameters

from ...base import AuthSessionRpc
from .v1 import password_pb2

if t.TYPE_CHECKING:
    from ingot_auth.api.context import BaseAuthRpcContext


class AuthPasswordRpc(AuthSessionRpc):
    """The change of the password of the caller, in the session of its token."""

    @t.final
    async def rpc_change_own_password(
        self,
        request: password_pb2.ChangeOwnPasswordRequest,
        context: "BaseAuthRpcContext",
    ) -> password_pb2.ChangeOwnPasswordResponse:
        parameters = AuthChangeOwnPasswordParameters(
            old=request.old_password, new=request.new_password
        )
        factory = self.project.auth.methods.password.op_change_own
        result = await self.rpc_run_operation(factory, parameters, context)
        return password_pb2.ChangeOwnPasswordResponse(revoked_count=result.revoked)
