"""The slices of the closed sessions over gRPC."""

__all__ = ("AuthGrpcSessionSlicesServicer",)

import typing as t

from ingot_auth.api.sessions.slices.v1 import slices_pb2, slices_pb2_grpc
from ingot_auth.slices import AuthListSlicesParameters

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
        response = slices_pb2.ListSlicesResponse()
        for kept in slices:
            message = response.slices.add(
                uid=kept.uid, count=kept.count, location=kept.location
            )
            message.since.FromDatetime(kept.since)
            message.until.FromDatetime(kept.until)
        return response
