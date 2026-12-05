"""The operations of an attribute of the profiles: its value set."""

__all__ = (
    "AuthAttrChanged",
    "AuthAttrProposed",
    "AuthSetAttrOperation",
    "AuthSetAttrParameters",
    "AuthSetOwnAttrOperation",
    "AuthSetOwnAttrParameters",
)

import typing as t
from dataclasses import dataclass

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions

from ingot_auth.caches import AuthCaller
from ingot_auth.storages import AuthProfileNotFoundError

if t.TYPE_CHECKING:
    from ingot_auth.attrs import AuthAttrValue

    from . import BaseAuthProfileAttrUnit


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthAttrProposed[ValueType]:
    """A value the policies of an attribute judge before it is kept."""

    profile_uid: str
    value: ValueType


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthAttrChanged[ValueType]:
    """
    The event of an attribute of a profile, its value changed: what it was,
    what it is, ``None`` not set.
    """

    profile_uid: str
    attr: str
    old: ValueType | None
    new: ValueType | None


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSetOwnAttrParameters:
    """A value of a request, of no type yet; ``None`` unsets it."""

    value: "AuthAttrValue | None"


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSetAttrParameters:
    """The uid of a profile and a value of a request; ``None`` unsets it."""

    profile_uid: str
    value: "AuthAttrValue | None"


class AuthSetOwnAttrOperation(BaseOperation[AuthSetOwnAttrParameters, None]):
    """
    Sets the value of the attribute of the profile of the caller.

    :raises AuthProfileNotFoundError: the caller has no profile, the root.
    :raises AuthAttrInvalidError: the value is not of the kind, or refused by
        the check of the attribute.
    :raises AuthAttrRefusedError: policies of the attribute refuse it.
    """

    parent: "BaseAuthProfileAttrUnit[t.Any]"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_SET_OWN)

    @t.override
    async def _run(
        self, parameters: AuthSetOwnAttrParameters, metadata: OperationMetadata
    ) -> None:
        caller = metadata.caller
        if not isinstance(caller, AuthCaller):
            raise AuthProfileNotFoundError.for_uid(caller.uid)
        value = None if parameters.value is None else self.parent.take(parameters.value)
        await self.parent.set_value(caller.uid, value, metadata)


class AuthSetAttrOperation(BaseOperation[AuthSetAttrParameters, None]):
    """
    Sets the value of the attribute of any profile: the support's.

    :raises AuthProfileNotFoundError: no profile has the uid.
    :raises AuthAttrInvalidError: the value is not of the kind, or refused by
        the check of the attribute.
    :raises AuthAttrRefusedError: policies of the attribute refuse it.
    """

    parent: "BaseAuthProfileAttrUnit[t.Any]"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_SET)

    @t.override
    async def _run(
        self, parameters: AuthSetAttrParameters, metadata: OperationMetadata
    ) -> None:
        value = None if parameters.value is None else self.parent.take(parameters.value)
        await self.parent.set_value(parameters.profile_uid, value, metadata)
