import datetime

import grpc
from ingots.testing import ProjectTestCase

from ingot_auth.api.sessions.v1 import sessions_pb2

from .steps import GameMixin, bear, read_lines


class OperatorScenario(GameMixin, ProjectTestCase):
    async def test_the_operator_lists_the_groups_and_their_grants(self) -> None:
        groups = {
            row[0]: row[1:]
            for row in read_lines(
                await self.operator.run("auth", "access", "groups", "list")
            )
        }
        signed_in = groups["auth.grp_signed_in"]
        for grant in (
            "auth.profiles=2",
            "auth.profiles.display_name=3",
            "auth.sessions=3",
            "auth.step_up.pin=1",
        ):
            self.assertIn(grant, signed_in)
        self.assertIn("auth.activities.grp_auditors", groups)

    async def test_a_group_granted_shows_on_the_next_call(self) -> None:
        uid, (token,) = await self.new_player()
        before = await self.get_own_profile(token)
        self.assertNotIn("auth.activities", before.permissions)
        group = "auth.activities.grp_auditors"
        await self.operator.run("auth", "access", "members", "add", group, uid)
        granted = await self.get_own_profile(token)
        self.assertEqual(granted.permissions["auth.activities"], 1)
        self.assertNotEqual(granted.hash, before.hash)
        members = await self.operator.run("auth", "access", "members", "list", group)
        self.assertIn(uid, members.split())
        self.assertEqual(
            await self.operator.run("auth", "access", "members", "list-groups", uid),
            f"{group}\n",
        )
        await self.operator.run("auth", "access", "members", "remove", group, uid)
        removed = await self.get_own_profile(token)
        self.assertEqual(
            (dict(removed.permissions), removed.hash),
            (dict(before.permissions), before.hash),
        )

    async def test_the_first_administrator_is_made_on_the_command_line(self) -> None:
        admin, (token,) = await self.new_player()
        player, _ = await self.new_player()
        request = sessions_pb2.ListSessionsRequest(profile_uid=player)
        await self.assert_refused(
            self.sessions.ListSessions(request, metadata=bear(token)),
            grpc.StatusCode.PERMISSION_DENIED,
            "PERMISSION_DENIED",
        )
        await self.operator.run(
            "auth", "access", "members", "add", "auth.sessions.grp_admins", admin
        )
        reply = await self.sessions.ListSessions(request, metadata=bear(token))
        self.assertEqual(len(reply.sessions), 1)

    async def test_the_operator_revokes_every_session_of_a_stolen_account(
        self,
    ) -> None:
        uid, tokens = await self.new_player(times=2)
        revoked = await self.operator.run("auth", "sessions", "revoke-all", uid)
        self.assertEqual(revoked, "2\n")
        for token in tokens:
            await self.assert_refused(
                self.get_own_profile(token),
                grpc.StatusCode.UNAUTHENTICATED,
                "SESSION_NOT_FOUND",
            )

    async def test_the_operator_reads_when_a_player_signed_in(self) -> None:
        uid, (kept, signed_out) = await self.new_player(times=2)
        await self.sign_out_of(signed_out)
        open_rows = read_lines(await self.operator.run("auth", "sessions", "list", uid))
        self.assertEqual(len(open_rows), 1)
        # none live of the other: the archive, a slice at a time
        month = datetime.datetime.now(datetime.UTC).strftime("%Y%m010000")
        slices = read_lines(
            await self.operator.run("auth", "sessions", "slices", "list")
        )
        self.assertIn(month, [row[0] for row in slices])
        rows = read_lines(
            await self.operator.run(
                "auth", "sessions", "list-closed", uid, "--slice", month
            )
        )
        self.assertEqual(
            [(row[1], row[5]) for row in rows], [("nickname", "signed_out")]
        )
        await self.get_own_profile(kept)

    async def test_the_operator_sweeps_the_expired_sessions(self) -> None:
        # none expired: a session lives longer than a run of the scenarios
        swept = await self.operator.run("auth", "sessions", "sweep")
        self.assertTrue(swept.strip().isdigit())

    async def test_the_auditor_finds_the_changes_of_a_player(self) -> None:
        uid, (token,) = await self.new_player()
        group = "auth.activities.grp_auditors"
        await self.operator.run("auth", "access", "members", "add", group, uid)
        rows = read_lines(
            await self.operator.run(
                "auth", "activities", "list", "--entity", f"auth.access.members:{uid}"
            )
        )
        self.assertEqual(
            [(row[1], row[3], row[7]) for row in rows],
            [("cli", "bind", f'group="{group}"')],
        )
        sign_ins = read_lines(
            await self.operator.run(
                "auth", "activities", "list", "--action", "sign_in", "--limit", "50"
            )
        )
        self.assertIn(f'uid="{uid}"', [field for row in sign_ins for field in row])
        await self.get_own_profile(token)

    async def test_the_auditor_lists_the_slices_of_the_log(self) -> None:
        await self.new_player()  # a sign-up, in the slice of this month
        month = datetime.datetime.now(datetime.UTC).strftime("%Y%m010000")
        slices = {
            row[0]: row[1:]
            for row in read_lines(
                await self.operator.run("auth", "activities", "slices", "list")
            )
        }
        since, _, count, location = slices[month]
        self.assertTrue(since.startswith(month[:4] + "-" + month[4:6] + "-01T00:00"))
        self.assertGreater(int(count), 0)
        self.assertEqual(location, f"auth_activities_{month}")
        rows = read_lines(
            await self.operator.run(
                "auth", "activities", "list", "--slice", month, "--limit", "1"
            )
        )
        self.assertEqual(len(rows), 1)

    async def test_the_slice_of_now_is_never_deleted(self) -> None:
        await self.new_player()  # a sign-up, in the slice of this month
        month = datetime.datetime.now(datetime.UTC).strftime("%Y%m010000")
        for archive in ("activities", "sessions"):
            with self.subTest(archive=archive):
                told = await self.operator.run_refused(
                    "auth", archive, "slices", "delete", month
                )
                self.assertIn(f"the slice '{month}' is not the oldest ended", told)

    async def test_a_profile_of_nobody_is_refused_by_its_error(self) -> None:
        told = await self.operator.run_refused(
            "auth", "access", "members", "list-groups", "nobody"
        )
        self.assertIn("no profile 'nobody'", told)
