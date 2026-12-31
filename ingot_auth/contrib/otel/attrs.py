"""The method of a flow, as the attribute ``method`` of its operations."""

__all__ = ("AuthMethodOTelAttrs", "AuthOTelMethod")

import typing as t
from enum import StrEnum


class AuthOTelMethod(StrEnum):
    """
    The methods of the catalogue of the addon; any other name, known to the
    project or not, is ``OTHER``: a name of the client is no value of a label.
    """

    NICKNAME = "nickname"
    EMAIL_CODE = "email_code"
    OTHER = "other"


class AuthMethodOTelAttrs(t.TypedDict):
    """The attributes of the operations that run a method."""

    method: AuthOTelMethod


def get_method_attrs(name: str) -> AuthMethodOTelAttrs:
    """The attributes of a run by the method of the name."""
    try:
        method = AuthOTelMethod(name)
    except ValueError:
        method = AuthOTelMethod.OTHER
    return {"method": method}
