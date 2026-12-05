"""The profiles as messages: the RPCs of their service, of no transport."""

__all__ = ("AuthProfilesRpc",)

import typing as t

from ..attrs.values import build_attr_value_message
from ..base import AuthSessionRpc
from ..step_up import get_proof_names
from .v1 import profiles_pb2

if t.TYPE_CHECKING:
    from ..context import BaseAuthRpcContext


class AuthProfilesRpc(AuthSessionRpc):
    """The profile of the caller, the values of its attributes among it."""

    @t.final
    async def rpc_get_own_profile(
        self, request: profiles_pb2.GetOwnProfileRequest, context: "BaseAuthRpcContext"
    ) -> profiles_pb2.GetOwnProfileResponse:
        factory = self.project.auth.profiles.op_get_own
        profile = await self.rpc_run_operation(factory, None, context)
        locked = set(get_proof_names(profile.step_up.locked))
        return profiles_pb2.GetOwnProfileResponse(
            attr_values=(
                build_attr_value_message(name, value)
                for name, value in sorted(profile.attr_values.items())
            ),
            permissions=profile.permissions,
            step_up=profiles_pb2.StepUp(
                kinds=(
                    profiles_pb2.StepUp.Kind(name=name, locked=name in locked)
                    for name in get_proof_names(profile.step_up.kinds)
                )
            ),
            hash=profile.hash,
        )
