"""
The test suite, with the callers it runs as and the masks it expects: a flag
tells no domain since ingots 0.34, so :func:`masks` puts each in that of its
unit in the projects of the tests, ``auth.sign_up`` for the sign-up.
"""

import contextlib
import io
import typing as t
from collections.abc import Mapping

from ingots.defaults.cli import CommandRunner
from ingots.defaults.operations import (
    Caller,
    CallersProvider,
    PermissionFlags,
    Permissions,
)
from ingots.defaults.project import Project

from ingot_auth.access.groups import (
    AuthGroupsUnit,
)
from ingot_auth.access.members import (
    AuthMembersUnit,
)
from ingot_auth.metadata import (
    AuthMetadataUnit,
)
from ingot_auth.methods.email_code import (
    AuthEmailCodeMethod,
)
from ingot_auth.methods.password import AuthPassword
from ingot_auth.project import AuthProject
from ingot_auth.storages import (
    AuthActivityQuery,
    AuthActivityRecord,
    AuthClosedSessionQuery,
    AuthSessionRecord,
)
from ingot_auth.step_up.pin import AuthPinUnit
from ingot_auth.methods.nickname import (
    AuthNicknameMethod,
)
from ingot_auth.profiles import (
    AuthProfilesUnit,
)
from ingot_auth.profiles.attrs import (
    AuthAttrsUnit,
)
from ingot_auth.profiles.tags import (
    AuthTagsUnit,
)
from ingot_auth.sessions.attrs import (
    AuthSessionAttrsUnit,
)
from ingot_auth.sessions import (
    AuthSessionsUnit,
)
from ingot_auth.sessions.presets import (
    AuthSessionPresetsUnit,
)
from ingot_auth.sign_in import (
    AuthSignInUnit,
)
from ingot_auth.sign_up import (
    AuthSignUpUnit,
)
from ingot_auth.testing.methods import (
    AuthTestingMethod,
)

# the options of a command run by a test, as a fixture of ingots.testing
# configures its project: the configs not printed, the logging of the run kept
QUIET: t.Final = (
    *("--config", "IS_PRINT_CONFIGS=off"),
    *("--config", "IS_CONFIGURE_LOGGING=off"),
)
ROOT: t.Final = CallersProvider.ROOT
ANONYMOUS: t.Final = Caller(uid="anonymous")

# the domain of the flags of each unit, its full name; a test registers its own
DOMAINS: t.Final[dict[type[PermissionFlags], str]] = {
    AuthAttrsUnit.Flags: "auth.profiles.attrs",
    AuthEmailCodeMethod.Flags: "auth.methods.email_code",
    AuthGroupsUnit.Flags: "auth.access.groups",
    AuthMembersUnit.Flags: "auth.access.members",
    AuthMetadataUnit.Flags: "auth.metadata",
    AuthNicknameMethod.Flags: "auth.methods.nickname",
    AuthPassword.Flags: "auth.methods.password",
    AuthPinUnit.Flags: "auth.step_up.pin",
    AuthProfilesUnit.Flags: "auth.profiles",
    AuthSessionAttrsUnit.Flags: "auth.sessions.attrs",
    AuthSessionPresetsUnit.Flags: "auth.sessions.presets",
    AuthSessionsUnit.Flags: "auth.sessions",
    AuthSignInUnit.Flags: "auth.sign_in",
    AuthSignUpUnit.Flags: "auth.sign_up",
    AuthTagsUnit.Flags: "auth.profiles.tags",
    AuthTestingMethod.Flags: "auth.methods.testing",
}


def masks(*items: PermissionFlags | Mapping[str, int]) -> Permissions:
    """The permissions of flags, each in the domain of its unit, and masks."""
    return Permissions(
        *(
            item if isinstance(item, Mapping) else {DOMAINS[type(item)]: int(item)}
            for item in items
        )
    )


# what auth.grp_signed_in grants every signed-in user of its own: its sessions,
# its profile, its password
OWN: t.Final = masks(
    AuthSessionsUnit.Flags.CAN_LIST_OWN,
    AuthSessionsUnit.Flags.CAN_REVOKE_OWN,
    AuthProfilesUnit.Flags.CAN_READ_OWN,
    AuthPassword.Flags.CAN_CHANGE,
)


async def find_activities(
    project: AuthProject, query: AuthActivityQuery = AuthActivityQuery()
) -> tuple[AuthActivityRecord, ...]:
    """
    The records of the whole log the query matches, the newest first, as many
    as its limit: its slices one by one, as an operator asks them.
    """
    archive = project.auth.storage.activities
    found: list[AuthActivityRecord] = []
    for kept in await archive.get_slices():
        found.extend(await archive.find(kept.uid, query))
    return tuple(found[: query.limit])


async def get_sessions(
    project: AuthProject, profile_uid: str
) -> tuple[AuthSessionRecord, ...]:
    """
    The sessions of a profile, open and closed, by the time they opened: the
    open ones and those of every slice of the archive.
    """
    sessions = project.auth.storage.sessions
    found = list(await sessions.get_open(profile_uid))
    query = AuthClosedSessionQuery(profile_uid=profile_uid, limit=1000)
    for kept in await sessions.closed.get_slices():
        found.extend(await sessions.closed.find(kept.uid, query))
    return tuple(sorted(found, key=lambda session: (session.opened_at, session.uid)))


async def get_session(project: AuthProject, session_uid: str) -> AuthSessionRecord:
    """A session by its uid, open or closed, of whichever profile."""
    for session in await get_sessions_of_all(project):
        if session.uid == session_uid:
            return session
    raise LookupError(session_uid)


async def get_sessions_of_all(project: AuthProject) -> tuple[AuthSessionRecord, ...]:
    sessions = project.auth.storage.sessions
    found = list(await sessions.get_all_open(None, 1000))
    for kept in await sessions.closed.get_slices():
        found.extend(
            await sessions.closed.find(kept.uid, AuthClosedSessionQuery(limit=1000))
        )
    return tuple(found)


class OperationsMixin:
    """
    The operations run on the project of a test case, as a transport runs
    them: by the runner of ingots, for a caller, ``ROOT`` by default, in a run
    of :attr:`RUN_UID`, one of its own each if ``None``.
    """

    RUN_UID: t.ClassVar[str | None] = None

    project: AuthProject

    async def run_operation(
        self, factory: t.Any, parameters: t.Any, caller: Caller = ROOT
    ) -> t.Any:
        operations = self.project.operations
        metadata = operations.create_metadata(caller, run_uid=self.RUN_UID)
        return await operations.runner.run(factory, parameters, metadata)


class CommandsMixin:
    """
    The command line of :attr:`PROJECT`, as an operator runs it: its code and
    what it prints, what argparse refuses its code too.
    """

    PROJECT: t.ClassVar[type[Project]]

    def run_project(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = CommandRunner(self.PROJECT, [*QUIET, *argv]).run()
            except SystemExit as error:  # argparse refuses what it cannot read
                code = int(error.code or 0)
        return code, out.getvalue()
