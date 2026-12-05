"""The RPCs of the method of an email and a code sent to it."""

__all__ = ("AuthEmailCodeRpc",)

import typing as t

from ingot_auth.api.attrs.values import build_attr_purposes, build_attr_values
from ingot_auth.api.results import build_sign_in_result, build_sign_up_result
from ingot_auth.methods.email_code import AuthEmailCodeStart
from ingot_auth.sign_in import AuthStartSignInParameters
from ingot_auth.sign_up import AuthStartSignUpParameters

from ..base import BaseAuthMethodRpc
from .v1 import email_code_pb2

if t.TYPE_CHECKING:
    from ingot_auth.api.context import BaseAuthRpcContext


class AuthEmailCodeRpc(BaseAuthMethodRpc):
    """
    The starts of the method of an email and a code, of the method in the
    slot ``email_code``: each asks for the code, which the client gives by
    the answer of the flow.
    """

    METHOD: t.ClassVar[str] = "email_code"

    @t.final
    async def rpc_start_sign_up(
        self, request: email_code_pb2.StartSignUpRequest, context: "BaseAuthRpcContext"
    ) -> email_code_pb2.StartSignUpResponse:
        parameters = AuthStartSignUpParameters(
            method=self.METHOD,
            parameters=AuthEmailCodeStart(email=request.email),
            context=build_attr_values(request.context),
            consent=build_attr_purposes(request.consent),
            transport=context.get_transport_values(),
        )
        factory = self.project.auth.sign_up.op_start
        result = await self.rpc_run_operation(factory, parameters, context)
        return email_code_pb2.StartSignUpResponse(result=build_sign_up_result(result))

    @t.final
    async def rpc_start_sign_in(
        self, request: email_code_pb2.StartSignInRequest, context: "BaseAuthRpcContext"
    ) -> email_code_pb2.StartSignInResponse:
        parameters = AuthStartSignInParameters(
            method=self.METHOD,
            parameters=AuthEmailCodeStart(email=request.email),
            context=build_attr_values(request.context),
            consent=build_attr_purposes(request.consent),
            transport=context.get_transport_values(),
        )
        factory = self.project.auth.sign_in.op_start
        result = await self.rpc_run_operation(factory, parameters, context)
        return email_code_pb2.StartSignInResponse(result=build_sign_in_result(result))
