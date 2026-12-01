"""The RPCs of the PIN of the profile of the caller, and of its reset."""

__all__ = ("AuthPinRpcMixin",)

import typing as t

from ingot_auth.step_up.pin import (
    AuthChangeOwnPinParameters,
    AuthDeleteOwnPinParameters,
    AuthPinUnit,
    AuthProvedSetOwnPinParameters,
    AuthResetPinParameters,
)

from ...base import AuthSessionRpcMixin
from .. import parse_proof
from .v1 import pin_pb2

if t.TYPE_CHECKING:
    from ingot_auth.api.context import BaseAuthRpcContext


class AuthPinRpcMixin(AuthSessionRpcMixin):
    """
    The PIN of the caller, in the session of its token, and its reset by an
    operator: of a project that takes the PIN in its step-up.
    """

    @t.final
    async def rpc_set_own_pin(
        self, request: pin_pb2.SetOwnPinRequest, context: "BaseAuthRpcContext"
    ) -> pin_pb2.SetOwnPinResponse:
        parameters = AuthProvedSetOwnPinParameters(
            pin=request.pin, proof=parse_proof(request.proof)
        )
        await self.rpc_run_operation(
            self._rpc_get_pin().op_set_own, parameters, context
        )
        return pin_pb2.SetOwnPinResponse()

    @t.final
    async def rpc_change_own_pin(
        self, request: pin_pb2.ChangeOwnPinRequest, context: "BaseAuthRpcContext"
    ) -> pin_pb2.ChangeOwnPinResponse:
        parameters = AuthChangeOwnPinParameters(
            old=request.old_pin, new=request.new_pin
        )
        factory = self._rpc_get_pin().op_change_own
        await self.rpc_run_operation(factory, parameters, context)
        return pin_pb2.ChangeOwnPinResponse()

    @t.final
    async def rpc_delete_own_pin(
        self, request: pin_pb2.DeleteOwnPinRequest, context: "BaseAuthRpcContext"
    ) -> pin_pb2.DeleteOwnPinResponse:
        parameters = AuthDeleteOwnPinParameters(pin=request.pin)
        factory = self._rpc_get_pin().op_delete_own
        await self.rpc_run_operation(factory, parameters, context)
        return pin_pb2.DeleteOwnPinResponse()

    @t.final
    async def rpc_reset_pin(
        self, request: pin_pb2.ResetPinRequest, context: "BaseAuthRpcContext"
    ) -> pin_pb2.ResetPinResponse:
        parameters = AuthResetPinParameters(profile_uid=request.profile_uid)
        await self.rpc_run_operation(self._rpc_get_pin().op_reset, parameters, context)
        return pin_pb2.ResetPinResponse()

    @t.final
    def _rpc_get_pin(self) -> AuthPinUnit:
        # the PIN is a slot of the project, none of the core: found by its path
        return self.project.auth.step_up.slots_find_entity("pin", AuthPinUnit)
