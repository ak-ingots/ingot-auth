"""The operations of the presets of the sessions."""

__all__ = (
    "AuthBindSessionAttrOperation",
    "AuthCreateSessionPresetOperation",
    "AuthDeleteSessionPresetOperation",
    "AuthProvedDeleteSessionPresetOperation",
    "AuthListSessionPresetBindingsOperation",
    "AuthListSessionPresetsOperation",
    "AuthRenameSessionPresetOperation",
    "AuthUnbindSessionAttrParameters",
    "AuthUnbindSessionAttrOperation",
    "BaseAuthSessionPresetsOperation",
)

import typing as t
from dataclasses import dataclass

from ingots.defaults.operations import OperationMetadata, Permissions

from ingot_auth.activities import AuthActivityContext
from ingot_auth.registry.operations import (
    AuthDeleteItemParameters,
    AuthProvedDeleteItemParameters,
    AuthRenameItemParameters,
    BaseAuthCreateItemOperation,
    BaseAuthDeleteItemOperation,
    BaseAuthListItemsOperation,
    BaseAuthRegistryOperation,
    BaseAuthRenameItemOperation,
)
from ingot_auth.step_up import BaseAuthProvedOperation
from ingot_auth.storages import (
    AuthActivityAction,
    AuthItemNotFoundError,
    AuthSessionPreset,
    AuthSessionPresetBinding,
    BaseAuthSessionPresetsStorage,
)

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject

    from . import AuthSessionPresetsUnit


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSessionAttrBound(AuthActivityContext):
    """The context of an attribute bound to a preset: which, and how required."""

    attr_uid: int
    required: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthSessionAttrUnbound(AuthActivityContext):
    """The context of an attribute unbound from a preset: which."""

    attr_uid: int


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthUnbindSessionAttrParameters:
    preset_uid: int
    attr_uid: int


class BaseAuthSessionPresetsOperation[ParametersType, ResultType](
    BaseAuthRegistryOperation[AuthSessionPreset, ParametersType, ResultType]
):
    """An operation of the presets of the sessions: works with their storage."""

    project: "AuthProject"

    @t.override
    def _get_registry(self) -> "AuthSessionPresetsUnit":
        return self.project.auth.sessions.presets

    @t.override
    def _get_storage(self) -> BaseAuthSessionPresetsStorage:
        return self.project.auth.storage.sessions.presets

    async def _get_attr_ids(self) -> set[int]:
        """The ids of the attributes of the sessions there are."""
        attrs = await self.project.auth.sessions.attrs.get_all()
        return {attr.uid for attr in attrs}


class AuthCreateSessionPresetOperation(
    BaseAuthCreateItemOperation[AuthSessionPreset],
    BaseAuthSessionPresetsOperation[AuthSessionPreset, AuthSessionPreset],
):
    parent: "AuthSessionPresetsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_CREATE)


class AuthListSessionPresetsOperation(
    BaseAuthListItemsOperation[AuthSessionPreset],
    BaseAuthSessionPresetsOperation[None, tuple[AuthSessionPreset, ...]],
):
    parent: "AuthSessionPresetsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_READ)


class AuthRenameSessionPresetOperation(
    BaseAuthRenameItemOperation[AuthSessionPreset],
    BaseAuthSessionPresetsOperation[AuthRenameItemParameters, AuthSessionPreset],
):
    parent: "AuthSessionPresetsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_RENAME)


class AuthDeleteSessionPresetOperation(
    BaseAuthDeleteItemOperation[AuthSessionPreset],
    BaseAuthSessionPresetsOperation[AuthDeleteItemParameters, None],
):
    """Deletes a preset with its bindings; its id is never given again."""

    parent: "AuthSessionPresetsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_DELETE)


class AuthBindSessionAttrOperation(
    BaseAuthSessionPresetsOperation[AuthSessionPresetBinding, AuthSessionPresetBinding]
):
    """
    Binds an attribute of the sessions to a preset, or tells anew whether the
    preset requires it, returning the binding.
    """

    parent: "AuthSessionPresetsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_BIND)

    @t.override
    async def _run(
        self, parameters: AuthSessionPresetBinding, metadata: OperationMetadata
    ) -> AuthSessionPresetBinding:
        if parameters.attr_uid not in await self._get_attr_ids():
            registry = self.project.auth.storage.sessions.attrs.REGISTRY
            raise AuthItemNotFoundError.for_uid(registry, parameters.attr_uid)
        async with self.project.auth.storage.transaction(owner=None):
            await self._get_storage().bind(parameters)
            await self._record(
                parameters.preset_uid,
                AuthActivityAction.BIND,
                metadata,
                AuthSessionAttrBound(
                    attr_uid=parameters.attr_uid, required=parameters.required
                ),
            )
        await self._forget()
        return parameters


class AuthUnbindSessionAttrOperation(
    BaseAuthSessionPresetsOperation[AuthUnbindSessionAttrParameters, None]
):
    """Unbinds an attribute of the sessions from a preset."""

    parent: "AuthSessionPresetsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_UNBIND)

    @t.override
    async def _run(
        self, parameters: AuthUnbindSessionAttrParameters, metadata: OperationMetadata
    ) -> None:
        async with self.project.auth.storage.transaction(owner=None):
            await self._get_storage().unbind(parameters.preset_uid, parameters.attr_uid)
            await self._record(
                parameters.preset_uid,
                AuthActivityAction.UNBIND,
                metadata,
                AuthSessionAttrUnbound(attr_uid=parameters.attr_uid),
            )
        await self._forget()


class AuthListSessionPresetBindingsOperation(
    BaseAuthSessionPresetsOperation[None, tuple[AuthSessionPresetBinding, ...]]
):
    """
    The bindings of the presets, by the preset, then by the attribute. A
    deleted attribute is not in them: it is gone from the presets with it.
    """

    parent: "AuthSessionPresetsUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_READ)

    @t.override
    async def _run(
        self, parameters: None, metadata: OperationMetadata
    ) -> tuple[AuthSessionPresetBinding, ...]:
        attr_uids = await self._get_attr_ids()
        bindings = await self.parent.get_bindings()
        return tuple(binding for binding in bindings if binding.attr_uid in attr_uids)


class AuthProvedDeleteSessionPresetOperation(
    BaseAuthProvedOperation[AuthProvedDeleteItemParameters, None]
):
    """The deletion, a protected operation: proved, then it runs as it is."""

    @t.override
    def _get_wrapped_cls(self) -> type[AuthDeleteSessionPresetOperation]:
        return AuthDeleteSessionPresetOperation
