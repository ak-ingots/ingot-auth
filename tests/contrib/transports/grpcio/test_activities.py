"""The activity log over gRPC."""

import datetime
import decimal

import grpc
from google.protobuf import struct_pb2, timestamp_pb2

from ingot_auth.api.activities.slices.v1 import slices_pb2
from ingot_auth.api.activities.v1 import activities_pb2
from ingot_auth.contrib.transports.grpcio.activities import ACTIONS
from ingot_auth.storages import AuthActivityAction
from ingot_auth.testing.contracts import create_record

from .fixtures import GrpcTestCase

NOW = datetime.datetime(2026, 11, 9, tzinfo=datetime.UTC)
HOUR = datetime.timedelta(hours=1)
NOVEMBER = "202611010000"
AUDITORS = "auth.activities.grp_auditors"


class ActivitiesTestCase(GrpcTestCase):
    async def append(self) -> None:
        """Two records in November, unlike in each field but the run."""
        first = create_record(
            entity_uid="1",
            when=NOW,
            context={
                "price": decimal.Decimal("1.50"),
                "at": NOW,
                "ids": [1],
                "nested": {"kind": "email"},
            },
        )
        second = create_record(
            who="a1",
            session_uid="s1",
            action=AuthActivityAction.EVICT,
            entity_type="auth.sessions",
            entity_uid="2",
            when=NOW + HOUR,
        )
        for record in (first, second):
            await self.project.auth.storage.activities.append(record.when, record)

    async def test_the_auditors_read_the_log_by_its_filters(self) -> None:
        client = await self.connect()
        auditor = await self.add_user("eve", AUDITORS)
        await self.append()
        since, until = (
            activities_pb2.ListActivitiesRequest(),
            activities_pb2.ListActivitiesRequest(),
        )
        since.since.FromDatetime(NOW + HOUR)
        until.until.FromDatetime(NOW + HOUR)
        filters = activities_pb2.ListActivitiesRequest
        for request, uids in (
            (filters(), ["2", "1"]),
            (filters(entity_type="auth.sessions"), ["2"]),
            (filters(entity_uid="1"), ["1"]),
            (filters(who="root"), ["1"]),
            (filters(session_uid="s1"), ["2"]),
            (filters(action=activities_pb2.ACTION_CREATE), ["1"]),
            (filters(limit=1), ["2"]),
            (since, ["2"]),
            (until, ["1"]),
        ):
            with self.subTest(str(request)):
                request.slice_uid = NOVEMBER
                listed = await client.auth_activities.ListActivities(
                    request, metadata=auditor.bearer
                )
                self.assertEqual([a.entity_uid for a in listed.activities], uids)

    async def test_a_filter_of_no_value_is_refused_not_dropped(self) -> None:
        client = await self.connect()
        auditor = await self.add_user("eve", AUDITORS)
        far = timestamp_pb2.Timestamp(seconds=2**40)
        filters = activities_pb2.ListActivitiesRequest
        unknown = filters()
        unknown.ParseFromString(b"\x28\x63")  # the action 99, of a newer client
        for name, request in (
            ("action", unknown),
            ("since", filters(since=far)),
            ("until", filters(until=far)),
        ):
            with self.subTest(name):
                await self.assert_refused(
                    client.auth_activities.ListActivities(
                        request, metadata=auditor.bearer
                    ),
                    grpc.StatusCode.INVALID_ARGUMENT,
                    "ATTR_VALUE_INVALID",
                    {"name": name},
                )

    async def test_an_activity_is_told_whole_a_decimal_and_a_time_as_texts(
        self,
    ) -> None:
        client = await self.connect()
        auditor = await self.add_user("eve", AUDITORS)
        await self.append()
        listed = await client.auth_activities.ListActivities(
            activities_pb2.ListActivitiesRequest(slice_uid=NOVEMBER),
            metadata=auditor.bearer,
        )
        context = struct_pb2.Struct()
        context.update(
            {
                "price": "1.50",
                "at": NOW.isoformat(),
                "ids": [1],
                "nested": {"kind": "email"},
            }
        )
        first = activities_pb2.Activity(
            who="root",
            action=activities_pb2.ACTION_CREATE,
            entity_type="auth.profiles.tags",
            entity_uid="1",
            run_uid="r1",
            context=context,
        )
        first.when.FromDatetime(NOW)
        second = activities_pb2.Activity(
            who="a1",
            session_uid="s1",
            action=activities_pb2.ACTION_EVICT,
            entity_type="auth.sessions",
            entity_uid="2",
            run_uid="r1",
        )
        second.when.FromDatetime(NOW + HOUR)
        self.assertEqual(list(listed.activities), [second, first])

    async def test_the_slices_are_listed_by_the_auditors_deleted_by_who_may(
        self,
    ) -> None:
        client = await self.connect()
        auditor = await self.add_user("eve", AUDITORS)
        admin = await self.add_user("root", "app.grp_admins")
        await self.append()
        slices = client.auth_activity_slices
        listed = await slices.ListSlices(
            slices_pb2.ListSlicesRequest(), metadata=auditor.bearer
        )
        (kept,) = [kept for kept in listed.slices if kept.uid == NOVEMBER]
        self.assertTrue(kept.location)
        november = slices_pb2.Slice(uid=NOVEMBER, count=2, location=kept.location)
        november.since.FromDatetime(datetime.datetime(2026, 11, 1))
        november.until.FromDatetime(datetime.datetime(2026, 12, 1))
        self.assertEqual(kept, november)
        delete = slices_pb2.DeleteSliceRequest(slice_uid=NOVEMBER)
        await self.assert_refused(
            slices.DeleteSlice(delete, metadata=auditor.bearer),
            grpc.StatusCode.PERMISSION_DENIED,
            "PERMISSION_DENIED",
        )
        deleted = await slices.DeleteSlice(delete, metadata=admin.bearer)
        self.assertEqual(deleted.slice, november)
        await self.assert_refused(
            slices.DeleteSlice(delete, metadata=admin.bearer),
            grpc.StatusCode.NOT_FOUND,
            "SLICE_NOT_FOUND",
            {"uid": NOVEMBER},
        )

    def test_every_action_is_told_by_its_name(self) -> None:
        self.assertEqual(
            {
                action: activities_pb2.Action.Name(message)
                for action, message in ACTIONS.items()
            },
            {action: f"ACTION_{action.value.upper()}" for action in AuthActivityAction},
        )
