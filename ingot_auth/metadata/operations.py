"""The operations of the metadata."""

__all__ = ("AuthGetMetadataOperation",)

import typing as t

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions

from ingot_auth.step_up.pin import AuthPinProof, AuthPinUnit
from ingot_auth.storages import AuthSessionAttrSource

from .data import (
    AuthMetadata,
    AuthMethodMetadata,
    AuthProfileMetadata,
    AuthSessionMetadata,
    AuthStepUpMetadata,
)

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject

    from . import AuthMetadataUnit


class AuthGetMetadataOperation(BaseOperation[None, AuthMetadata]):
    """
    The metadata: a client asks for it before signing in. Of the sessions it
    gives only what is the client's: the attributes the transport, the
    provider or the server give are not, nor are their bindings. The methods
    are those of the slots of the methods, each with its flows open or
    closed; the step-up its kinds of a proof.
    """

    project: "AuthProject"
    parent: "AuthMetadataUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_READ)

    @t.override
    async def _run(self, parameters: None, metadata: OperationMetadata) -> AuthMetadata:
        return AuthMetadata(
            profile=await self._get_profile(),
            session=await self._get_session(),
            methods=self._get_methods(),
            step_up=self._get_step_up(),
        )

    async def _get_profile(self) -> AuthProfileMetadata:
        profiles = self.project.auth.profiles
        return AuthProfileMetadata(
            tags=await profiles.tags.get_all(), attrs=await profiles.attrs.get_all()
        )

    async def _get_session(self) -> AuthSessionMetadata:
        sessions = self.project.auth.sessions
        attrs = tuple(
            attr
            for attr in await sessions.attrs.get_all()
            if attr.source is AuthSessionAttrSource.CLIENT
        )
        attr_uids = {attr.uid for attr in attrs}
        bindings = await sessions.presets.get_bindings()
        return AuthSessionMetadata(
            attrs=attrs,
            presets=await sessions.presets.get_all(),
            bindings=tuple(b for b in bindings if b.attr_uid in attr_uids),
        )

    def _get_step_up(self) -> AuthStepUpMetadata:
        step_up = self.project.auth.step_up
        pin = step_up.get_verifier(AuthPinProof)
        return AuthStepUpMetadata(
            kinds=tuple(step_up.get_verifiers()),
            pin_lengths=pin.get_lengths() if isinstance(pin, AuthPinUnit) else None,
        )

    def _get_methods(self) -> tuple[AuthMethodMetadata, ...]:
        return tuple(
            AuthMethodMetadata(
                name=method.get_name(),
                sign_up=method.get_sign_up_enabled(),
                sign_in=method.get_sign_in_enabled(),
            )
            for method in self.project.auth.methods.get_all()
        )
