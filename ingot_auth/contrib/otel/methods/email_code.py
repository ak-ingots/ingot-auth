"""The code by mail with its operations telling the method to OpenTelemetry."""

__all__ = (
    "AuthOTelEmailCodeMethod",
    "AuthOTelSendCodeOperation",
    "AuthOTelSendDenialOperation",
)

import typing as t

from ingot_otel import OTelOperation
from ingots.puer import Factory

from ingot_auth.methods.email_code import AuthEmailCodeMethod
from ingot_auth.methods.email_code.operations import (
    AuthSendCodeOperation,
    AuthSendCodeParameters,
    AuthSendDenialOperation,
    AuthSendDenialParameters,
)

from ..attrs import AuthMethodOTelAttrs, get_method_attrs


class AuthOTelSendCodeOperation(
    OTelOperation[AuthSendCodeParameters, None, AuthMethodOTelAttrs],
    AuthSendCodeOperation,
):
    """The sending of a code, the class of the core told for it."""

    OTEL_CLASS = AuthSendCodeOperation.__qualname__

    @t.override
    def _get_otel_attrs(
        self, parameters: AuthSendCodeParameters
    ) -> AuthMethodOTelAttrs:
        return get_method_attrs(parameters.method)


class AuthOTelSendDenialOperation(
    OTelOperation[AuthSendDenialParameters, None, AuthMethodOTelAttrs],
    AuthSendDenialOperation,
):
    """The sending of a denial, the class of the core told for it."""

    OTEL_CLASS = AuthSendDenialOperation.__qualname__

    @t.override
    def _get_otel_attrs(
        self, parameters: AuthSendDenialParameters
    ) -> AuthMethodOTelAttrs:
        return get_method_attrs(parameters.method)


class AuthOTelEmailCodeMethod(AuthEmailCodeMethod):
    """The code by mail whose operations tell their method."""

    op_send_code = Factory(AuthOTelSendCodeOperation)
    op_send_denial = Factory(AuthOTelSendDenialOperation)
