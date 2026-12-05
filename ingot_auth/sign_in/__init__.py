"""
The sign-in: a method verifies who it is, in steps, and the sign-in finds the
profile bound to what the method verified, checks the profile may sign in by
the method and opens a session of it, giving its token. A step replies no
sooner than the strategy of its timing says, the slot ``timing``, none by
default, which a project declares.
"""

__all__ = (
    "AuthAnswerSignInOperation",
    "AuthAnswerSignInParameters",
    "AuthFloorTiming",
    "AuthNoTiming",
    "AuthSignInChallenge",
    "AuthSignInContext",
    "AuthSignInResult",
    "AuthSignInUnit",
    "AuthSignedIn",
    "AuthStartSignInOperation",
    "AuthStartSignInParameters",
    "BaseAuthTiming",
)

import typing as t

from ingots.defaults.operations import (
    BaseOperation,
    OperationsOwner,
    PermissionFlags,
    Permissions,
    PermissionsSlot,
)
from ingots.puer import Factories, Factory, Slot, Unit

from ingot_auth.methods import AuthStepped

from .contexts import AuthSignInContext
from .data import AuthSignedIn, AuthSignInChallenge
from .operations import (
    AuthAnswerSignInOperation,
    AuthAnswerSignInParameters,
    AuthSignInResult,
    AuthStartSignInOperation,
    AuthStartSignInParameters,
)
from .timings import AuthFloorTiming, AuthNoTiming, BaseAuthTiming


class AuthSignInUnit(OperationsOwner, Unit):
    """
    The operations of the sign-in, a start and the answers to it, and the
    strategy of their timing in the slot ``timing``, none by default; its
    context, of the slot ``context``, and the listeners of its steps,
    ``ev_stepped``.
    """

    class Flags(PermissionFlags):
        """
        The operations of the sign-in: a server gives ``CAN_SIGN_IN`` to who may
        sign in, anyone while the sign-in is open.
        """

        CAN_SIGN_IN = 1 << 0

    permissions = PermissionsSlot(Flags)

    context = Slot(AuthSignInContext)
    ev_stepped = Factories[BaseOperation[AuthStepped, None]]()

    op_start = Factory(AuthStartSignInOperation)
    op_answer = Factory(AuthAnswerSignInOperation)

    timing = Slot(BaseAuthTiming)  # type: ignore[type-abstract]

    @t.final
    def get_anonymous_permissions(self) -> Permissions:
        """What the sign-in gives the anonymous caller: its ``CAN_SIGN_IN``."""
        # always for now: what limits the sign-ins, their number, their rate,
        # comes later as a strategy in a slot, not as a toggle
        return self.permissions(self.permissions.flags.CAN_SIGN_IN)
