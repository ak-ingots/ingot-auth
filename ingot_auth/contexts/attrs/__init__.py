"""The attributes of the contexts of the auth: what its flows read."""

__all__ = ("AuthDeviceAttrUnit", "AuthIpAttrUnit", "AuthLocaleAttrUnit")

import typing as t

from ingot_auth.attrs import AuthAttrPurpose

from ..base import AuthAttrSource, BaseAuthContextAttrUnit


class AuthDeviceAttrUnit(BaseAuthContextAttrUnit[str]):
    """The device of a sign-in, as its client names it: the list of the sessions."""

    PURPOSE = AuthAttrPurpose.NECESSARY
    MAX_LENGTH: t.ClassVar[int] = 128

    @t.override
    def _check(self, value: str) -> bool:
        return 0 < len(value) <= self.MAX_LENGTH and value.isprintable()


class AuthLocaleAttrUnit(BaseAuthContextAttrUnit[str]):
    """The language of the user, a tag of BCP 47: the mail of a code."""

    PURPOSE = AuthAttrPurpose.FUNCTIONAL
    MAX_LENGTH: t.ClassVar[int] = 128

    @t.override
    def _check(self, value: str) -> bool:
        if len(value) > self.MAX_LENGTH:
            return False
        parts = value.split("-")
        return 2 <= len(parts[0]) <= 3 and all(
            part.isascii() and part.isalnum() and 1 <= len(part) <= 8 for part in parts
        )


class AuthIpAttrUnit(BaseAuthContextAttrUnit[str]):
    """
    The address of a request: the transport's, never the client's, none of a
    peer of no IP.
    """

    PURPOSE = AuthAttrPurpose.NECESSARY
    SOURCE = AuthAttrSource.TRANSPORT
