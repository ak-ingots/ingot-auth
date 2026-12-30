"""The change of a password by its user, its event and its mail."""

import asyncio
import contextvars
import typing as t
import unittest
from unittest import mock

from ingot_mail.contrib.memory import MemoryMailer
from ingots.defaults.operations import (
    BaseOperation,
    Caller,
    OperationMetadata,
    Permissions,
)
from ingots.puer import Factories, Slot

from ingot_auth.callers import AuthNotSignedInError
from ingot_auth.contrib.storages.memory import (
    AuthMemoryActivitiesStorage,
    AuthMemorySecretsStorage,
    AuthMemoryStorage,
)
from ingot_auth.methods import (
    AuthMethodInvalidError,
    AuthMethodRefusedError,
    AuthVerified,
)
from ingot_auth.methods.nickname import AuthNicknameStart
from ingot_auth.methods.password import (
    AuthChangeOwnPasswordParameters,
    AuthPassword,
    AuthPasswordChanged,
    AuthPasswordLengthPolicy,
    AuthPasswordRefusedError,
    AuthPasswordSetPolicies,
)
from ingot_auth.sessions import AuthSessionsUnit
from ingot_auth.sign_in import AuthSignedIn, AuthStartSignInParameters
from ingot_auth.storages import (
    AuthActivityAction,
    AuthActivityQuery,
    AuthIdentity,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
)

from tests import ROOT, OperationsMixin, find_activities, get_session, masks
from tests.methods.test_nickname import NicknameProject, NoIdentifierPolicy
from tests.methods.test_password import (
    TstAuthUnit,
    TstMethodsUnit,
    TstPassword,
    TstPbkdf2Hasher,
    TstProject,
)
from tests.sessions import NOW, ClockFixture

OLD: t.Final = "correct horse battery staple"
NEW: t.Final = "another horse battery staple"


class ChangePasswordBase(
    OperationsMixin, ClockFixture, unittest.IsolatedAsyncioTestCase
):
    """a1 of an email and a nickname, signed in on a phone and on a laptop."""

    @t.override
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        await self.set_up(self.create_project())

    def create_project(self) -> TstProject:
        return TstProject()

    async def set_up(self, project: TstProject, email: str = "a1@example.com") -> None:
        self.project = project
        auth_unit = project.auth
        self.sessions, self.password = auth_unit.sessions, auth_unit.methods.password
        profiles_unit = auth_unit.storage.profiles
        for kind, value in (("email", email), ("nickname", "alice")):
            if value:
                await profiles_unit.identities.create(
                    AuthIdentity(kind=kind, value=value, profile_uid="a1")
                )
        await profiles_unit.secrets.put("a1", await self.password.hash(OLD))
        self.phone = await self.sessions.open("a1", "nickname")
        self.laptop = await self.sessions.open("a1", "nickname")
        await self.sessions.authenticate(self.phone.token)  # cached
        self.caller = await self.sessions.authenticate(self.laptop.token)

    async def change(
        self, old: str = OLD, new: str = NEW, caller: Caller | None = None
    ) -> int:
        """Changes it, giving how many sessions it closed."""
        result = await self.run_operation(
            self.password.op_change_own,
            AuthChangeOwnPasswordParameters(old=old, new=new),
            caller or self.caller,
        )
        return int(result.revoked)


class ChangePasswordTestCase(ChangePasswordBase):
    async def get_mails(self) -> list[tuple[tuple[str, ...], str]]:
        """The mails sent once the subscribers of the change are done."""
        async with asyncio.timeout(10):
            await self.project.events.join()
        return self.get_sent()

    def get_sent(self) -> list[tuple[tuple[str, ...], str]]:
        mailer = self.project.mail.mailer
        assert isinstance(mailer, MemoryMailer)
        return [(mail.to, mail.text) for mail in mailer.get_sent()]

    async def assert_unchanged(self) -> None:
        self.assertTrue(await self.password.verify(OLD, "a1"))
        await self.sessions.authenticate(self.phone.token)
        self.assertEqual(await self.get_mails(), [])
        self.assertEqual(await find_activities(self.project), ())

    async def test_a_user_changes_its_password_and_is_told(self) -> None:
        await self.change()
        self.assertEqual(self.get_sent(), [])  # the reply first, the mail after
        self.assertTrue(await self.password.verify(NEW, "a1"))
        self.assertFalse(await self.password.verify(OLD, "a1"))
        [(to, text)] = await self.get_mails()
        self.assertEqual(to, ("a1@example.com",))
        self.assertIn("2026-11-12 12:00 UTC", text)
        for password in (OLD, NEW):
            self.assertNotIn(password, text)

    async def test_the_other_sessions_are_closed_this_one_kept(self) -> None:
        other = await self.sessions.open("b2", "nickname")
        self.assertEqual(await self.change(), 1)
        with self.assertRaises(AuthSessionNotFoundError):
            await self.sessions.authenticate(self.phone.token)
        for kept in (self.laptop, other):
            await self.sessions.authenticate(kept.token)
        phone = await get_session(self.project, self.phone.session_uid)
        self.assertIs(phone.close_reason, AuthSessionCloseReason.REVOKED)
        records = await find_activities(self.project, AuthActivityQuery(who="a1"))
        self.assertCountEqual(
            [(r.entity_type, r.entity_uid, r.action) for r in records],
            [
                ("auth.methods.password", "a1", AuthActivityAction.UPDATE),
                ("auth.sessions", self.phone.session_uid, AuthActivityAction.REVOKE),
            ],
        )

    async def test_both_passwords_are_normalized(self) -> None:
        await self.change(
            old="ｃｏｒｒｅｃｔ" + OLD[7:], new="ａｎｏｔｈｅｒ" + NEW[7:]
        )
        self.assertTrue(await self.password.verify(NEW, "a1"))

    async def test_a_password_too_long_is_refused(self) -> None:
        for old, new in (("x" * 1025, NEW), (OLD, "x" * 1025)):
            with self.subTest(old=len(old), new=len(new)):
                with self.assertRaises(AuthMethodInvalidError):
                    await self.change(old=old, new=new)
        await self.assert_unchanged()

    async def test_a_wrong_old_password_is_refused(self) -> None:
        with self.assertRaises(AuthPasswordRefusedError):
            await self.change(old="a wrong old password")
        await self.assert_unchanged()

    async def test_a_new_one_breaking_the_policies_is_refused(self) -> None:
        with self.assertRaises(AuthMethodInvalidError) as error:
            await self.change(new="short")
        self.assertEqual(
            (error.exception.field, error.exception.policies), ("password", ("length",))
        )
        await self.assert_unchanged()

    async def test_the_policies_of_a_change_are_its_own(self) -> None:
        await self.set_up(StrictProject())
        with self.assertRaises(AuthMethodInvalidError) as error:
            await self.change(new="alice in the wonderland")
        self.assertEqual(error.exception.policies, ("identifier",))
        await self.assert_unchanged()

    async def test_a_profile_with_no_password_is_refused_in_the_same_time(
        self,
    ) -> None:
        session = await self.sessions.open("b2", "email_code")
        caller = await self.sessions.authenticate(session.token)
        with mock.patch.object(
            TstPassword, "_verify", autospec=True, return_value=True
        ) as verify:
            with self.assertRaises(AuthPasswordRefusedError):
                await self.change(caller=caller)
        verify.assert_called_once()

    async def test_a_change_needs_its_flag_and_a_session(self) -> None:
        self.assertEqual(
            self.password.op_change_own().get_permissions(),
            masks(AuthPassword.Flags.CAN_CHANGE_OWN),
        )
        with self.assertRaises(AuthNotSignedInError):
            await self.change(caller=ROOT)

    async def test_a_password_changed_meanwhile_is_refused(self) -> None:
        replace = AuthMemorySecretsStorage._replace
        theirs = await self.password.hash("the horse of another request")

        async def changed_before(self: t.Any, uid: str, old: str, new: str) -> None:
            self._secrets[uid] = theirs
            await replace(self, uid, old, new)

        with mock.patch.object(AuthMemorySecretsStorage, "_replace", changed_before):
            with self.assertRaises(AuthPasswordRefusedError):
                await self.change()
        self.assertEqual(await self.get_mails(), [])
        await self.sessions.authenticate(self.phone.token)

    async def test_a_change_failing_midway_leaves_nothing(self) -> None:
        append = AuthMemoryActivitiesStorage._append

        async def fail_last(self: t.Any, kept: t.Any, record: t.Any) -> None:
            if record.action == AuthActivityAction.REVOKE:  # all written by then
                raise OSError
            await append(self, kept, record)

        with mock.patch.object(AuthMemoryActivitiesStorage, "_append", fail_last):
            with self.assertRaises(OSError):
                await self.change()
        await self.assert_unchanged()

    async def test_a_profile_of_no_email_is_told_by_no_mail(self) -> None:
        await self.set_up(TstProject(), email="")
        await self.change()
        self.assertEqual(await self.get_mails(), [])

    async def test_no_password_goes_into_the_logs(self) -> None:
        with self.assertLogs("ingots.defaults.operations", "DEBUG") as logs:
            await self.change()
            with self.assertRaises(AuthPasswordRefusedError):
                await self.change()
            await self.get_mails()
        shown = "\n".join(logs.output)
        self.assertIn("AuthChangeOwnPasswordParameters()", shown)
        for secret in (OLD, NEW, "alice", "a1@example.com"):
            self.assertNotIn(secret, shown)

    async def test_an_application_takes_the_event_its_own_way(self) -> None:
        project = StrictProject()
        await self.set_up(project)
        await self.change()
        self.assertEqual(await self.get_mails(), [])
        self.assertEqual(
            project.seen,
            [
                AuthPasswordChanged(
                    profile_uid="a1",
                    session_uid=self.laptop.session_uid,
                    changed_at=NOW,
                )
            ],
        )


class SignInMeanwhileTestCase(ChangePasswordBase):
    """A sign-in by the old password while the password is changed."""

    @t.override
    def create_project(self) -> TstProject:
        project = NicknameProject()

        async def join(project: NicknameProject) -> None:
            await project.events.join()  # the mails, sent by the project alive

        self.addAsyncCleanup(join, project)
        return t.cast(TstProject, project)

    async def sign_in(self) -> AuthSignedIn:
        start = AuthNicknameStart(nickname="alice", password=OLD)
        result = await self.run_operation(
            self.project.auth.sign_in.op_start,
            AuthStartSignInParameters(method="nickname", parameters=start),
        )
        assert isinstance(result, AuthSignedIn)
        return result

    async def get_open(self) -> list[str]:
        sessions_unit = self.project.auth.storage.sessions
        return [session.uid for session in await sessions_unit.get_open("a1")]

    async def get_actions(self, action: AuthActivityAction) -> list[str]:
        records = await find_activities(self.project, AuthActivityQuery(action=action))
        return [record.entity_uid for record in records]

    async def test_verified_before_the_change_it_is_refused(self) -> None:
        permissions = type(self.project.auth.access.permissions)
        get_permissions = permissions.get_permissions

        async def remove() -> None:
            secrets = self.project.auth.storage.profiles.secrets
            assert isinstance(secrets, AuthMemorySecretsStorage)
            secrets._secrets.clear()

        begin = AuthMemoryStorage._begin
        for name, act in (("changed", self.change), ("removed", remove)):
            for is_begun in (False, True):
                with self.subTest(name, is_begun=is_begun):
                    await self.asyncSetUp()
                    acts = iter([act])

                    async def act_once() -> None:
                        for act in acts:
                            # another request: out of the context of the sign-in
                            context = contextvars.Context()
                            await asyncio.create_task(act(), context=context)

                    async def get_late(*args: t.Any) -> t.Any:
                        # the password verified, no transaction begun yet
                        if not is_begun:
                            await act_once()
                        return await get_permissions(*args)

                    async def begin_late(*args: t.Any) -> t.Any:
                        # as the sign-in waits for the profile
                        await act_once()
                        return await begin(*args)

                    with (
                        mock.patch.object(permissions, "get_permissions", get_late),
                        mock.patch.object(AuthMemoryStorage, "_begin", begin_late),
                        mock.patch.object(AuthSessionsUnit, "make_room") as make_room,
                        self.assertRaises(AuthMethodRefusedError),
                    ):
                        await self.sign_in()
                    make_room.assert_not_called()  # no session of the user closed
                    actions = await self.get_actions(AuthActivityAction.SIGN_IN)
                    self.assertEqual(actions, [])
                    self.assertIn(self.laptop.session_uid, await self.get_open())

    def test_the_secret_is_in_no_repr(self) -> None:
        self.assertNotIn(
            "s3cret", repr(AuthVerified(subject="a", verified_by="s3cret"))
        )

    async def test_a_password_hashed_again_by_the_sign_in_signs_in(self) -> None:
        secrets = self.project.auth.storage.profiles.secrets
        await secrets.put("a1", TstPbkdf2Hasher().hash(OLD))
        signed_in = await self.sign_in()
        self.assertIn("scrypt", await secrets.get("a1"))
        await self.sessions.authenticate(signed_in.token)


class AuditOperation(BaseOperation[AuthPasswordChanged, None]):
    """A subscriber of the application."""

    project: "StrictProject"

    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(
        self, parameters: AuthPasswordChanged, metadata: OperationMetadata
    ) -> None:
        self.project.seen.append(parameters)


class StrictPassword(TstPassword):
    """A policy of a change alone; the mail dropped, the audit in its place."""

    policies_change = AuthPasswordSetPolicies(
        AuthPasswordLengthPolicy, NoIdentifierPolicy
    )
    ev_changed = Factories[BaseOperation[AuthPasswordChanged, None]](AuditOperation)


class StrictMethodsUnit(TstMethodsUnit):
    password = Slot(StrictPassword)


class StrictAuthUnit(TstAuthUnit):
    methods = Slot(StrictMethodsUnit)


class StrictProject(TstProject):
    auth = Slot(StrictAuthUnit)

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[AuthPasswordChanged] = []
