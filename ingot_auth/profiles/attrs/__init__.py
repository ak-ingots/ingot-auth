"""
The attributes of the profiles: each a unit of a module of its own, bound
by a slot of the profiles of the application, ``auth.profiles.display_name``,
its full name its domain and the key of its value in the document of the
profile; managed by itself, its flags, its operations, its policies, its
event. The catalogue gives the name to show, :class:`AuthDisplayNameAttrUnit`;
the profiles bind none.
"""

__all__ = (
    "AuthAttrChanged",
    "AuthAttrNotFoundError",
    "AuthAttrProposed",
    "AuthAttrRefusedError",
    "AuthDisplayNameAttrUnit",
    "AuthSetAttrOperation",
    "AuthSetAttrParameters",
    "AuthSetOwnAttrOperation",
    "AuthSetOwnAttrParameters",
    "BaseAuthProfileAttrUnit",
)

from .base import BaseAuthProfileAttrUnit
from .display_name import AuthDisplayNameAttrUnit
from .errors import AuthAttrNotFoundError, AuthAttrRefusedError
from .operations import (
    AuthAttrChanged,
    AuthAttrProposed,
    AuthSetAttrOperation,
    AuthSetAttrParameters,
    AuthSetOwnAttrOperation,
    AuthSetOwnAttrParameters,
)
