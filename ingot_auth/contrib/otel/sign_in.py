"""The sign-in with the method told to OpenTelemetry."""

__all__ = ("AuthOTelSignInUnit", "AuthOTelStartSignInOperation")

import typing as t

from ingot_otel import OTelOperation
from ingots.puer import Factory

from ingot_auth.sign_in import AuthSignInResult, AuthSignInUnit
from ingot_auth.sign_in.operations import (
    AuthStartSignInOperation,
    AuthStartSignInParameters,
)

from .attrs import AuthMethodOTelAttrs, get_method_attrs


class AuthOTelStartSignInOperation(
    OTelOperation[AuthStartSignInParameters, AuthSignInResult, AuthMethodOTelAttrs],
    AuthStartSignInOperation,
):
    """A start of the sign-in, the class of the core told for it."""

    OTEL_CLASS = AuthStartSignInOperation.__qualname__

    @t.override
    def _get_otel_attrs(
        self, parameters: AuthStartSignInParameters
    ) -> AuthMethodOTelAttrs:
        return get_method_attrs(parameters.method)


class AuthOTelSignInUnit(AuthSignInUnit):
    """The sign-in whose start tells its method."""

    op_start = Factory(AuthOTelStartSignInOperation)
