"""The attributes of the profiles as messages: the RPCs of their service."""

__all__ = ("AuthProfileAttrsRpc",)

import typing as t

from ingot_auth.attrs import AuthAttrValue
from ingot_auth.profiles.attrs import AuthSetAttrParameters, AuthSetOwnAttrParameters

from ...attrs.v1 import attrs_pb2
from ...attrs.values import build_attr_value
from ...base import AuthSessionRpc
from .v1 import attrs_pb2 as profile_attrs_pb2

if t.TYPE_CHECKING:
    from ...context import BaseAuthRpcContext


class AuthProfileAttrsRpc(AuthSessionRpc):
    """
    The values of the attributes of the profiles, an attribute by its full
    name, a value of no variant unsetting it.
    """

    @t.final
    async def rpc_set_own_attr(
        self,
        request: profile_attrs_pb2.SetOwnAttrRequest,
        context: "BaseAuthRpcContext",
    ) -> profile_attrs_pb2.SetOwnAttrResponse:
        """
        :raises AuthAttrNotFoundError: no attribute has the name.
        :raises AuthAttrValueInvalidError: the value is of no kind.
        """
        attr_unit = self.project.auth.profiles.get_attr(request.value.name)
        parameters = AuthSetOwnAttrParameters(value=_build_value(request.value))
        await self.rpc_run_operation(attr_unit.op_set_own, parameters, context)
        return profile_attrs_pb2.SetOwnAttrResponse()

    @t.final
    async def rpc_set_attr(
        self, request: profile_attrs_pb2.SetAttrRequest, context: "BaseAuthRpcContext"
    ) -> profile_attrs_pb2.SetAttrResponse:
        """
        :raises AuthAttrNotFoundError: no attribute has the name.
        :raises AuthAttrValueInvalidError: the value is of no kind.
        """
        attr_unit = self.project.auth.profiles.get_attr(request.value.name)
        parameters = AuthSetAttrParameters(
            profile_uid=request.profile_uid, value=_build_value(request.value)
        )
        await self.rpc_run_operation(attr_unit.op_set, parameters, context)
        return profile_attrs_pb2.SetAttrResponse()


def _build_value(message: attrs_pb2.AttrValue) -> AuthAttrValue | None:
    # a value of no variant is no value: the attribute unset
    if message.WhichOneof("value") is None:
        return None
    return build_attr_value(message)
