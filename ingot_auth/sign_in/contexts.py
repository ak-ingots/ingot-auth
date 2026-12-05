"""The context of the sign-in: what a request of it gives."""

__all__ = ("AuthSignInContext",)

from ingot_auth.contexts import AuthFlowContext


class AuthSignInContext(AuthFlowContext):
    """
    The context of the sign-in, of the slot ``context`` of its unit: an
    application or an addon adds its attributes by a subclass of it, its
    factory declared again in that slot.
    """
