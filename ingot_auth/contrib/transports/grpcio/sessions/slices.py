"""The slices of the closed sessions over gRPC."""

__all__ = ("AuthGrpcSessionSlicesServicer",)

import typing as t

from ingot_auth.api.sessions.slices.v1 import slices_pb2, slices_pb2_grpc
from ingot_auth.slices import AuthDeleteSliceParameters, AuthListSlicesParameters
from ingot_auth.storages import AuthSlice

from ..base import BaseAuthGrpcServicer, Context


class AuthGrpcSessionSlicesServicer(
    BaseAuthGrpcServicer, slices_pb2_grpc.SlicesServicer
):
    """The slices of the closed sessions, listed by the admins."""

    @t.override
    async def ListSlices(
        self, request: slices_pb2.ListSlicesRequest, context: Context
    ) -> slices_pb2.ListSlicesResponse:
        factory = self.project.auth.sessions.slices.op_list
        slices = await self.run_operation(factory, AuthListSlicesParameters(), context)
        return slices_pb2.ListSlicesResponse(
            slices=[_build_slice(kept) for kept in slices]
        )

    @t.override
    async def DeleteSlice(
        self, request: slices_pb2.DeleteSliceRequest, context: Context
    ) -> slices_pb2.DeleteSliceResponse:
        factory = self.project.auth.sessions.slices.op_delete
        parameters = AuthDeleteSliceParameters(slice_uid=request.slice_uid)
        deleted = await self.run_operation(factory, parameters, context)
        return slices_pb2.DeleteSliceResponse(slice=_build_slice(deleted))


def _build_slice(kept: AuthSlice) -> slices_pb2.Slice:
    message = slices_pb2.Slice(uid=kept.uid, count=kept.count, location=kept.location)
    message.since.FromDatetime(kept.since)
    message.until.FromDatetime(kept.until)
    return message
