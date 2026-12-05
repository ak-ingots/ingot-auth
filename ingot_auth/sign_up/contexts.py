"""The context of the sign-up: what a request of it gives."""

__all__ = ("AuthSignUpContext",)

from ingot_auth.contexts import AuthFlowContext


class AuthSignUpContext(AuthFlowContext):
    """
    The context of the sign-up, of the slot ``context`` of its unit: an
    application or an addon adds its attributes by a subclass of it, its
    factory declared again in that slot.
    """
