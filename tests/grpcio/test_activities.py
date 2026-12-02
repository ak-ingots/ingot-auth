"""The activity log over gRPC."""

import datetime
import decimal

import grpc
from ingot_grpcio.grpc.errors import GrpcError

from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.api.sessions.slices.v1 import slices_pb2 as sessions_slices_pb2
from ingot_auth.api.activities.slices.v1 import slices_pb2
from ingot_auth.api.activities.v1 import activities_pb2
from ingot_auth.contrib.transports.grpcio.activities import ACTIONS
from ingot_auth.testing.contracts import create_record
from ingot_auth.storages import (
    AuthActivityAction,
    AuthMembership,
    AuthSessionCloseReason,
    AuthSessionRecord,
)


from .fixtures import GrpcTestCase, HOUR, NOVEMBER, NOW, TstNicknameProject


class ActivitiesTestCase(GrpcTestCase):
    async def test_the_auditors_read_the_log(self) -> None:
        client = await self.connect(TstNicknameProject)
        nickname = client.auth_methods_nickname
        signed_up = (
            await nickname.SignUp(
                nickname_pb2.SignUpRequest(
                    nickname="Eve", password="pass word pass word"
                )
            )
        ).result.signed_up
        signed_in = (
            await nickname.SignIn(
                nickname_pb2.SignInRequest(
                    nickname="eve", password="pass word pass word"
                )
            )
        ).result.signed_in
        storage = self.project.auth.storage
        await storage.access.members.add(
            AuthMembership(
                group="auth.activities.grp_auditors", profile_uid=signed_up.uid
            )
        )
        context = {"price": decimal.Decimal("1.50"), "at": NOW, "ids": [1], "m": {}}
        for record in (
            create_record(context=context, when=NOW),
            create_record(session_uid="s1", entity_uid="2", when=NOW + HOUR),
        ):
            await storage.activities.append(record.when, record)
        bearer = [("authorization", f"Bearer {signed_in.token}")]
        request = activities_pb2.ListActivitiesRequest(
            entity_type="auth.profiles.tags",
            entity_uid="1",
            who="root",
            action=activities_pb2.ACTION_CREATE,
            slice_uid=NOVEMBER,
        )
        request.since.FromDatetime(NOW)
        request.until.FromDatetime(NOW + HOUR)
        (activity,) = (
            await client.auth_activities.ListActivities(request, metadata=bearer)
        ).activities
        self.assertEqual(
            (activity.who, activity.session_uid, activity.action, activity.run_uid),
            ("root", "", activities_pb2.ACTION_CREATE, "r1"),
        )
        self.assertEqual(
            dict(activity.context),
            {"price": "1.50", "at": NOW.isoformat(), "ids": [1.0], "m": {}},
        )
        everything = await client.auth_activities.ListActivities(
            activities_pb2.ListActivitiesRequest(session_uid="s1", slice_uid=NOVEMBER),
            metadata=bearer,
        )
        self.assertEqual([a.entity_uid for a in everything.activities], ["2"])
        slices = await client.auth_activity_slices.ListSlices(
            slices_pb2.ListSlicesRequest(), metadata=bearer
        )
        self.assertIn(NOVEMBER, [kept.uid for kept in slices.slices])
        (november,) = [kept for kept in slices.slices if kept.uid == NOVEMBER]
        self.assertEqual(
            (november.since.ToDatetime(tzinfo=datetime.UTC), november.count),
            (datetime.datetime(2026, 11, 1, tzinfo=datetime.UTC), 2),
        )
        with self.assertRaises(GrpcError) as error:
            await client.auth_activity_slices.DeleteSlice(
                slices_pb2.DeleteSliceRequest(slice_uid=NOVEMBER), metadata=bearer
            )
        self.assertEqual(error.exception.reason, "PERMISSION_DENIED")
        await storage.access.members.add(
            AuthMembership(group="app.grp_archivists", profile_uid=signed_up.uid)
        )
        await self.project.auth.sessions.forget_callers(signed_up.uid)
        # the slice of the sign-up is of now, later than November
        deleted = await client.auth_activity_slices.DeleteSlice(
            slices_pb2.DeleteSliceRequest(slice_uid=NOVEMBER), metadata=bearer
        )
        self.assertEqual((deleted.slice.uid, deleted.slice.count), (NOVEMBER, 2))
        with self.assertRaises(GrpcError) as error:
            await client.auth_activity_slices.DeleteSlice(
                slices_pb2.DeleteSliceRequest(slice_uid=slices.slices[0].uid),
                metadata=bearer,
            )
        self.assertEqual(
            (error.exception.code, error.exception.reason),
            (grpc.StatusCode.FAILED_PRECONDITION, "SLICE_NOT_DELETABLE"),
        )
        # the closed sessions alike: one closed in November
        closed = AuthSessionRecord(
            uid="s0",
            profile_uid="a0",
            method="nickname",
            token_hash="h0",
            attr_values={},
            opened_at=NOW,
            seen_at=NOW,
            closed_at=NOW,
            close_reason=AuthSessionCloseReason.SIGNED_OUT,
        )
        await storage.sessions.closed.append(NOW, closed)
        closing = await client.auth_session_slices.DeleteSlice(
            sessions_slices_pb2.DeleteSliceRequest(slice_uid=NOVEMBER),
            metadata=bearer,
        )
        self.assertEqual((closing.slice.uid, closing.slice.count), (NOVEMBER, 1))
        with self.assertRaises(GrpcError) as error:
            await client.auth_activities.ListActivities(
                activities_pb2.ListActivitiesRequest(slice_uid="202001010000"),
                metadata=bearer,
            )
        self.assertEqual(
            (error.exception.code, error.exception.reason, error.exception.metadata),
            (grpc.StatusCode.NOT_FOUND, "SLICE_NOT_FOUND", {"uid": "202001010000"}),
        )

    async def test_every_action_has_its_message(self) -> None:
        self.assertEqual(set(ACTIONS), set(AuthActivityAction))
