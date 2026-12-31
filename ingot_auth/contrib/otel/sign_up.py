"""The sign-up with the method told to OpenTelemetry."""

__all__ = ("AuthOTelSignUpUnit", "AuthOTelStartSignUpOperation")

import typing as t

from ingot_otel import OTelOperation
from ingots.puer import Factory

from ingot_auth.sign_up import AuthSignUpResult, AuthSignUpUnit
from ingot_auth.sign_up.operations import (
    AuthStartSignUpOperation,
    AuthStartSignUpParameters,
)

from .attrs import AuthMethodOTelAttrs, get_method_attrs


class AuthOTelStartSignUpOperation(
    OTelOperation[AuthStartSignUpParameters, AuthSignUpResult, AuthMethodOTelAttrs],
    AuthStartSignUpOperation,
):
    """A start of the sign-up, the class of the core told for it."""

    OTEL_CLASS = AuthStartSignUpOperation.__qualname__

    @t.override
    def _get_otel_attrs(
        self, parameters: AuthStartSignUpParameters
    ) -> AuthMethodOTelAttrs:
        return get_method_attrs(parameters.method)


class AuthOTelSignUpUnit(AuthSignUpUnit):
    """The sign-up whose start tells its method."""

    op_start = Factory(AuthOTelStartSignUpOperation)
