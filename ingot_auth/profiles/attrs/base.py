"""The base of an attribute of the profiles: its value and its management."""

__all__ = ("BaseAuthProfileAttrUnit",)

import abc
import datetime
import decimal
import typing as t

from ingots.defaults.operations import (
    BaseOperation,
    OperationMetadata,
    OperationsOwner,
    PermissionFlags,
    Permissions,
    PermissionsSlot,
)
from ingots.puer import Factory

from ingot_auth.attrs import BaseAuthAttrUnit
from ingot_auth.policies import AuthPolicyViolationError, get_violated_policies
from ingot_auth.storages import AuthActivityAction

from .errors import AuthAttrRefusedError
from .operations import (
    AuthAttrChanged,
    AuthAttrProposed,
    AuthSetAttrOperation,
    AuthSetOwnAttrOperation,
)

if t.TYPE_CHECKING:
    from ingots.puer import BoundFactories

    from ingot_auth.project import AuthProject


class BaseAuthProfileAttrUnit[
    ValueType: (bool, int, decimal.Decimal, datetime.datetime, datetime.date, str)
](OperationsOwner, BaseAuthAttrUnit[ValueType]):
    """
    An attribute of a profile, its manager: its value in the document of the
    profile, under its full name; the flags of its domain, which its
    operations require, ``op_set_own`` and ``op_set``; a value judged by its
    check, then by its policies, ``policies``, a group of operations each
    raising ``AuthPolicyViolationError``; its change published to
    ``ev_changed`` once committed. An attribute declares both, typed by its
    kind: ``policies = Factories[BaseOperation[AuthAttrProposed[str],
    None]]()``. What every signed-in user may of it is of its hook
    :meth:`_get_signed_in_permissions`, its own read and set here.
    """

    class Flags(PermissionFlags):
        """
        The flags of the domain of an attribute, its full name: each kept
        for good, as the masks are stored and sent.
        """

        CAN_READ_OWN = 1 << 0
        CAN_SET_OWN = 1 << 1
        CAN_SET = 1 << 2

    project: "AuthProject"

    permissions = PermissionsSlot(Flags)

    op_set_own = Factory(AuthSetOwnAttrOperation)
    op_set = Factory(AuthSetAttrOperation)

    @property
    @abc.abstractmethod
    def policies(
        self,
    ) -> "BoundFactories[BaseOperation[AuthAttrProposed[ValueType], t.Any]]":
        raise NotImplementedError(f"{type(self).__qualname__}.policies")

    @property
    @abc.abstractmethod
    def ev_changed(
        self,
    ) -> "BoundFactories[BaseOperation[AuthAttrChanged[ValueType], None]]":
        raise NotImplementedError(f"{type(self).__qualname__}.ev_changed")

    @t.final
    def get_kind(self) -> type:
        """The type of its values, of the parameter of its class."""
        return self._attr_kind

    @t.final
    def get_signed_in_permissions(self) -> Permissions:
        """What every signed-in user may of it."""
        return self._get_signed_in_permissions()

    @t.final
    async def get_value(self, profile_uid: str) -> ValueType | None:
        """The value of a profile, ``None`` not set."""
        values = await self.project.auth.storage.profiles.get_attr_values(
            profile_uid, {self.full_name: self._attr_kind}
        )
        return t.cast(ValueType | None, values.get(self.full_name))

    @t.final
    async def set_value(
        self, profile_uid: str, value: ValueType | None, metadata: OperationMetadata
    ) -> None:
        """
        Sets the value of a profile, a value of the kind, checked; ``None``
        unsets it: what its operations run, and the code of the server that
        sets it by itself. Judged by its policies, kept and recorded in a
        transaction of the profile, the callers of the profile forgotten, so
        that the next request of each tells it, then its event published.

        :raises AuthAttrRefusedError: policies refuse it.
        :raises AuthProfileNotFoundError: no profile has the uid.
        """
        if value is not None:
            await self._check_policies(profile_uid, value, metadata)
        auth = self.project.auth
        async for transaction in auth.sessions.change_callers(profile_uid):
            async with transaction:
                old = await self.get_value(profile_uid)
                await auth.storage.profiles.set_attr_value(
                    profile_uid, self.full_name, value
                )
                await auth.activities.record(
                    self, profile_uid, AuthActivityAction.UPDATE, metadata
                )
        if old != value:
            event = AuthAttrChanged(
                profile_uid=profile_uid, attr=self.full_name, old=old, new=value
            )
            self.project.events.publish(self.ev_changed, event, metadata)

    def _get_signed_in_permissions(self) -> Permissions:
        flags = self.permissions.flags
        return self.permissions(flags.CAN_READ_OWN, flags.CAN_SET_OWN)

    @t.final
    async def _check_policies(
        self, profile_uid: str, value: ValueType, metadata: OperationMetadata
    ) -> None:
        proposed = AuthAttrProposed(profile_uid=profile_uid, value=value)
        try:
            await self.project.operations.run_all_in_group(
                self.policies, proposed, metadata
            )
        except* AuthPolicyViolationError as violations:
            names = get_violated_policies(violations)
            raise AuthAttrRefusedError.for_policies(
                self.full_name, names
            ) from violations
