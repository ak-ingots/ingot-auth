"""The operations of the metadata."""

__all__ = ("AuthGetMetadataOperation",)

import typing as t

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions

from ingot_auth.step_up.pin import AuthPinProof, AuthPinUnit

from .data import (
    AuthContextMetadata,
    AuthMetadata,
    AuthMethodMetadata,
    AuthStepUpMetadata,
)

if t.TYPE_CHECKING:
    from ingot_auth.attrs import AuthAttrInfo
    from ingot_auth.project import AuthProject

    from . import AuthMetadataUnit


class AuthGetMetadataOperation(BaseOperation[None, AuthMetadata]):
    """
    The metadata: a client asks for it before signing in. The methods are
    those of the slots of the methods, each with its flows open or closed;
    the step-up its kinds of a proof; the attributes of a profile those a
    signed-in user reads its own; the contexts of the flows what a client
    gives them.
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
            methods=self._get_methods(),
            step_up=self._get_step_up(),
            profile_attrs=self._get_profile_attrs(),
            contexts=tuple(
                AuthContextMetadata(name=context.full_name, attrs=context.describe())
                for context in (
                    self.project.auth.sign_up.context,
                    self.project.auth.sign_in.context,
                )
            ),
        )

    def _get_profile_attrs(self) -> "tuple[AuthAttrInfo, ...]":
        return tuple(
            attr.describe()
            for attr in self.project.auth.profiles.get_attrs()
            if attr.get_signed_in_permissions().has(
                attr.permissions(attr.permissions.flags.CAN_READ_OWN)
            )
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
