"""The operations of the profiles."""

__all__ = ("AuthGetOwnProfileOperation",)

import typing as t

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions

from ingot_auth.caches import AuthCaller
from ingot_auth.step_up import AuthProofState
from ingot_auth.storages import AuthProfileNotFoundError

from .data import AuthOwnProfile, AuthOwnStepUp

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject

    from . import AuthProfilesUnit


class AuthGetOwnProfileOperation(BaseOperation[None, AuthOwnProfile]):
    """
    The profile of the caller, its values, its permissions, its step-up and
    the hash its replies tell.

    :raises AuthProfileNotFoundError: the caller has no profile, the root.
    """

    project: "AuthProject"
    parent: "AuthProfilesUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.CAN_READ_OWN)

    @t.override
    async def _run(
        self, parameters: None, metadata: OperationMetadata
    ) -> AuthOwnProfile:
        caller = metadata.caller
        if not isinstance(caller, AuthCaller):
            raise AuthProfileNotFoundError.for_uid(caller.uid)
        values = await self.parent.get_own_values(caller.uid, caller.permissions)
        states = await self.project.auth.step_up.get_states(caller.uid)
        return AuthOwnProfile(
            attr_values=values,
            permissions=dict(caller.permissions),
            step_up=AuthOwnStepUp(
                kinds=tuple(states),
                locked=tuple(
                    k for k, s in states.items() if s is AuthProofState.LOCKED
                ),
            ),
            hash=caller.profile_hash,
        )
