"""The auth unit: the sign-up, the sign-in and the sessions of the project."""

__all__ = ("AuthUnit",)

import typing as t

from ingots.defaults.operations import Caller
from ingots.puer import Slot, Unit

from ingot_auth.access import AuthAccessUnit
from ingot_auth.access.groups import (
    AuthGroupsOwner,
    AuthSignedInGroup,
    AuthSystemGroup,
)
from ingot_auth.activities import AuthActivitiesUnit
from ingot_auth.caches import AuthCache
from ingot_auth.dispatchers import BaseAuthDispatcher
from ingot_auth.metadata import AuthMetadataUnit
from ingot_auth.methods import AuthMethodsUnit
from ingot_auth.profiles import AuthProfilesUnit
from ingot_auth.sessions import AuthSessionsUnit
from ingot_auth.sign_in import AuthSignInUnit
from ingot_auth.sign_out import AuthSignOutUnit
from ingot_auth.sign_up import AuthSignUpUnit
from ingot_auth.step_up import AuthStepUpUnit
from ingot_auth.storages import AuthStorage


class AuthUnit(AuthGroupsOwner, Unit):
    """
    The auth of the project: the profiles and the sessions, each with its
    registries, the access, the groups of the users and their members, the
    methods, none here, with the policies of what a user types, the sign-up,
    the sign-in, the sign-out, the step-up of a protected operation, the
    metadata, the activity log, and the storage, the cache and the
    dispatcher of the operations run in the background, abstract here: the
    project declares them with a backend in a subclass. Its groups are of
    the whole auth: ``auth.grp_signed_in``, of every signed-in user, and
    ``auth.grp_system``, of its caller, :meth:`get_caller`, none keeping
    members.
    """

    grp_signed_in = Slot(AuthSignedInGroup)
    grp_system = Slot(AuthSystemGroup)

    storage = Slot(AuthStorage)  # type: ignore[type-abstract]
    cache = Slot(AuthCache)
    dispatcher = Slot(BaseAuthDispatcher)  # type: ignore[type-abstract]
    methods = Slot(AuthMethodsUnit)
    profiles = Slot(AuthProfilesUnit)
    sessions = Slot(AuthSessionsUnit)
    access = Slot(AuthAccessUnit)
    sign_up = Slot(AuthSignUpUnit)
    sign_in = Slot(AuthSignInUnit)
    sign_out = Slot(AuthSignOutUnit)
    step_up = Slot(AuthStepUpUnit)
    metadata = Slot(AuthMetadataUnit)
    activities = Slot(AuthActivitiesUnit)

    @t.final
    def get_caller(self) -> Caller:
        """
        The caller of the auth, ``auth.system``, given what ``grp_system``
        grants: of what the server does by itself, a session expiring, and of
        a call of the API bearing no token. Built on each call, so that a
        toggle changed at run time reaches it.
        """
        permissions = self.grp_system.get_permissions()
        return Caller(uid="auth.system", permissions=permissions)
