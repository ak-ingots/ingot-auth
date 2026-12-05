"""The metadata as messages: the RPC of its service, of no transport."""

__all__ = (
    "AuthMetadataRpc",
    "build_method_message",
    "build_step_up_message",
)

import typing as t

from ingot_auth.metadata import (
    AuthMethodMetadata,
    AuthStepUpMetadata,
)

from ..attrs.values import build_attr_info_message
from ..base import AuthRpc
from ..step_up import get_proof_names
from .v1 import metadata_pb2

if t.TYPE_CHECKING:
    from ..context import BaseAuthRpcContext


class AuthMetadataRpc(AuthRpc):
    """
    The metadata, public unless told otherwise: a client asks for it before
    signing in, so it runs for the caller of the auth, ``auth.system``,
    whatever a call bears, whom the group ``auth.grp_system`` grants
    ``CAN_READ``; an application closes it by taking the flag off in that
    group, its class in its slot.
    """

    @t.final
    async def rpc_get_metadata(
        self, request: metadata_pb2.GetMetadataRequest, context: "BaseAuthRpcContext"
    ) -> metadata_pb2.GetMetadataResponse:
        metadata = await self.rpc_run_operation(
            self.project.auth.metadata.op_get, None, context
        )
        return metadata_pb2.GetMetadataResponse(
            methods=(build_method_message(method) for method in metadata.methods),
            step_up=build_step_up_message(metadata.step_up),
            profile_attrs=(
                build_attr_info_message(info) for info in metadata.profile_attrs
            ),
            contexts=(
                metadata_pb2.Context(
                    name=context.name,
                    attrs=(build_attr_info_message(info) for info in context.attrs),
                )
                for context in metadata.contexts
            ),
        )


def build_method_message(method: AuthMethodMetadata) -> metadata_pb2.Method:
    """Internal: the message of a method."""
    return metadata_pb2.Method(
        name=method.name, sign_up=method.sign_up, sign_in=method.sign_in
    )


def build_step_up_message(step_up: AuthStepUpMetadata) -> metadata_pb2.StepUp:
    """Internal: the message of the metadata of the step-up."""
    kinds = []
    for name in get_proof_names(step_up.kinds):
        kind = metadata_pb2.StepUp.Kind(name=name)
        if name == "pin" and (lengths := step_up.pin_lengths) is not None:
            kind.pin.CopyFrom(
                metadata_pb2.StepUp.PinPolicy(
                    min_length=lengths.min, max_length=lengths.max or 0
                )
            )
        kinds.append(kind)
    return metadata_pb2.StepUp(kinds=kinds)
