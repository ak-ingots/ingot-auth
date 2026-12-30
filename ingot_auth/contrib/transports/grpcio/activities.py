"""The activity log over gRPC."""

__all__ = (
    "ACTIONS",
    "AuthGrpcActivitiesBinding",
    "AuthGrpcActivitiesServicer",
    "AuthGrpcActivitySlicesServicer",
)

import datetime
import decimal
import typing as t

from ingot_grpcio.grpc.services import GrpcService

from ingot_auth.activities import AuthListActivitiesParameters
from ingot_auth.api.activities.slices.v1 import slices_pb2, slices_pb2_grpc
from ingot_auth.api.activities.v1 import activities_pb2, activities_pb2_grpc
from ingot_auth.api.attrs.errors import AuthAttrValueInvalidError
from ingot_auth.api.attrs.values import build_datetime
from ingot_auth.slices import AuthDeleteSliceParameters, AuthListSlicesParameters
from ingot_auth.storages import AuthActivityAction, AuthActivityRecord, AuthSlice

from .base import BaseAuthGrpcServicer, Context

#: The action of an activity as the contract names it, each of the domain.
ACTIONS: t.Final[dict[AuthActivityAction, activities_pb2.Action.ValueType]] = {
    AuthActivityAction.CREATE: activities_pb2.ACTION_CREATE,
    AuthActivityAction.UPDATE: activities_pb2.ACTION_UPDATE,
    AuthActivityAction.DELETE: activities_pb2.ACTION_DELETE,
    AuthActivityAction.BIND: activities_pb2.ACTION_BIND,
    AuthActivityAction.UNBIND: activities_pb2.ACTION_UNBIND,
    AuthActivityAction.SIGN_IN: activities_pb2.ACTION_SIGN_IN,
    AuthActivityAction.SIGN_OUT: activities_pb2.ACTION_SIGN_OUT,
    AuthActivityAction.REVOKE: activities_pb2.ACTION_REVOKE,
    AuthActivityAction.EXPIRE: activities_pb2.ACTION_EXPIRE,
    AuthActivityAction.EVICT: activities_pb2.ACTION_EVICT,
}
ACTIONS_BY_MESSAGE: t.Final = {message: action for action, message in ACTIONS.items()}


class AuthGrpcActivitiesServicer(
    BaseAuthGrpcServicer, activities_pb2_grpc.ActivitiesServicer
):
    """The activity log, read by the auditors."""

    @t.override
    async def ListActivities(
        self, request: activities_pb2.ListActivitiesRequest, context: Context
    ) -> activities_pb2.ListActivitiesResponse:
        has = request.HasField
        parameters = AuthListActivitiesParameters(
            entity_type=request.entity_type if has("entity_type") else None,
            entity_uid=request.entity_uid if has("entity_uid") else None,
            who=request.who if has("who") else None,
            session_uid=request.session_uid if has("session_uid") else None,
            action=_build_action(request.action),
            since=build_datetime("since", request.since) if has("since") else None,
            until=build_datetime("until", request.until) if has("until") else None,
            limit=request.limit or 100,
            slice_uid=request.slice_uid if has("slice_uid") else None,
        )
        factory = self.project.auth.activities.op_list
        records = await self.run_operation(factory, parameters, context)
        return activities_pb2.ListActivitiesResponse(
            activities=[build_activity_message(record) for record in records]
        )


def _build_action(
    message: activities_pb2.Action.ValueType,
) -> AuthActivityAction | None:
    if message == activities_pb2.ACTION_UNSPECIFIED:
        return None
    try:
        return ACTIONS_BY_MESSAGE[message]
    except KeyError:
        # of a newer client: with no filter it would get every activity
        raise AuthAttrValueInvalidError.for_name("action") from None


class AuthGrpcActivitySlicesServicer(
    BaseAuthGrpcServicer, slices_pb2_grpc.SlicesServicer
):
    """The slices of the activity log, listed by the auditors."""

    @t.override
    async def ListSlices(
        self, request: slices_pb2.ListSlicesRequest, context: Context
    ) -> slices_pb2.ListSlicesResponse:
        factory = self.project.auth.activities.slices.op_list
        slices = await self.run_operation(factory, AuthListSlicesParameters(), context)
        return slices_pb2.ListSlicesResponse(
            slices=[_build_slice(kept) for kept in slices]
        )

    @t.override
    async def DeleteSlice(
        self, request: slices_pb2.DeleteSliceRequest, context: Context
    ) -> slices_pb2.DeleteSliceResponse:
        factory = self.project.auth.activities.slices.op_delete
        parameters = AuthDeleteSliceParameters(slice_uid=request.slice_uid)
        deleted = await self.run_operation(factory, parameters, context)
        return slices_pb2.DeleteSliceResponse(slice=_build_slice(deleted))


class AuthGrpcActivitiesBinding:
    auth_activities = GrpcService(
        activities_pb2_grpc.ActivitiesStub, AuthGrpcActivitiesServicer
    )
    auth_activity_slices = GrpcService(
        slices_pb2_grpc.SlicesStub, AuthGrpcActivitySlicesServicer
    )


def build_activity_message(record: AuthActivityRecord) -> activities_pb2.Activity:
    """Internal: the message of a record of the log, its context a struct."""
    message = activities_pb2.Activity(
        who=record.who,
        session_uid=record.session_uid or "",
        action=ACTIONS[record.action],
        entity_type=record.entity_type,
        entity_uid=record.entity_uid,
        run_uid=record.run_uid,
    )
    message.context.update(t.cast("dict[str, t.Any]", _build_json(record.context)))
    message.when.FromDatetime(record.when)
    return message


def _build_json(value: object) -> object:
    # what a struct of protobuf takes: a decimal and a time as texts
    if isinstance(value, (decimal.Decimal, datetime.datetime)):
        return str(value) if isinstance(value, decimal.Decimal) else value.isoformat()
    if isinstance(value, dict):
        return {key: _build_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_build_json(item) for item in value]
    return value


def _build_slice(kept: AuthSlice) -> slices_pb2.Slice:
    message = slices_pb2.Slice(uid=kept.uid, count=kept.count, location=kept.location)
    message.since.FromDatetime(kept.since)
    message.until.FromDatetime(kept.until)
    return message
