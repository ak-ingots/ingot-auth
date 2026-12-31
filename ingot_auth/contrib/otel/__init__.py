"""
The attributes of the operations of the sign-in and the sign-up told to
OpenTelemetry by ingot-otel, under the extra ``otel``: the classes of the slots
of the core to declare in their place.
"""

__all__ = (
    "AuthMethodOTelAttrs",
    "AuthOTelEmailCodeMethod",
    "AuthOTelMethod",
    "AuthOTelSendCodeOperation",
    "AuthOTelSendDenialOperation",
    "AuthOTelSignInUnit",
    "AuthOTelSignUpUnit",
    "AuthOTelStartSignInOperation",
    "AuthOTelStartSignUpOperation",
)

from .attrs import AuthMethodOTelAttrs, AuthOTelMethod
from .methods.email_code import (
    AuthOTelEmailCodeMethod,
    AuthOTelSendCodeOperation,
    AuthOTelSendDenialOperation,
)
from .sign_in import AuthOTelSignInUnit, AuthOTelStartSignInOperation
from .sign_up import AuthOTelSignUpUnit, AuthOTelStartSignUpOperation
