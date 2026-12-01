"""
The problems of the exceptions of the auth over HTTP: the statuses of the
contract, as problems of RFC 9457.
"""

__all__ = (
    "AuthStarlettePinInvalidPolicy",
    "AuthStarletteProofLockedPolicy",
    "AuthStarletteSignInRequiredPolicy",
    "AuthStarletteProofNotConfiguredPolicy",
    "AuthStarletteProofRefusedPolicy",
    "AuthStarletteProofRequiredPolicy",
    "AuthStarletteErrorsUnit",
    "AuthStarletteAttemptNotFoundPolicy",
    "AuthStarletteGroupNotFoundPolicy",
    "AuthStarletteIdentityConflictPolicy",
    "AuthStarletteItemConflictPolicy",
    "AuthStarletteItemInvalidPolicy",
    "AuthStarletteItemNotFoundPolicy",
    "AuthStarletteMethodDeniedPolicy",
    "AuthStarletteMethodInvalidPolicy",
    "AuthStarletteMethodNotFoundPolicy",
    "AuthStarletteMethodRefusedPolicy",
    "AuthStarletteMethodUnsupportedPolicy",
    "AuthStarletteOwnSessionNotFoundPolicy",
    "AuthStarlettePasswordRefusedPolicy",
    "AuthStarlettePermissionsPolicy",
    "AuthStarletteProfileNotFoundPolicy",
    "AuthStarletteSessionExpiredPolicy",
    "AuthStarletteSessionNotFoundPolicy",
    "AuthStarletteSessionsLimitPolicy",
    "BaseAuthStarletteErrorPolicy",
)

import typing as t

from ingot_starlette.contrib.protobuf import get_http_status
from ingot_starlette.starlette.errors import (
    BaseStaticStarletteErrorPolicy,
    StarletteErrorsUnit,
)
from ingots.puer import Slot

from ingot_auth.api.errors import (
    AuthAttemptNotFoundErrorMixin,
    AuthGroupNotFoundErrorMixin,
    AuthIdentityConflictErrorMixin,
    AuthItemConflictErrorMixin,
    AuthItemInvalidErrorMixin,
    AuthItemNotFoundErrorMixin,
    AuthMethodDeniedErrorMixin,
    AuthMethodInvalidErrorMixin,
    AuthMethodNotFoundErrorMixin,
    AuthMethodRefusedErrorMixin,
    AuthMethodUnsupportedErrorMixin,
    AuthOwnSessionNotFoundErrorMixin,
    AuthPasswordRefusedErrorMixin,
    AuthPinInvalidErrorMixin,
    AuthProofLockedErrorMixin,
    AuthProofNotConfiguredErrorMixin,
    AuthProofRefusedErrorMixin,
    AuthProofRequiredErrorMixin,
    AuthPermissionsErrorMixin,
    AuthProfileNotFoundErrorMixin,
    AuthSessionExpiredErrorMixin,
    AuthSessionNotFoundErrorMixin,
    AuthSessionsLimitErrorMixin,
    AuthSignInRequiredErrorMixin,
    BaseAuthErrorMixin,
)


class BaseAuthStarletteErrorPolicy(BaseAuthErrorMixin, BaseStaticStarletteErrorPolicy):
    """
    A policy of an exception of the auth over HTTP: the status of its mixin
    of the contract, of the status of HTTP of its code (AIP-193), its
    reason, domain and metadata as the extensions of the problem, as the
    ``ErrorInfo`` of gRPC tells them, for a client to tell them apart by
    ``reason``.
    """

    @t.override
    @classmethod
    def __init_subclass__(cls, **kwargs: t.Any) -> None:
        if hasattr(cls, "RPC_CODE"):
            cls.STATUS = get_http_status(cls.RPC_CODE)
        super().__init_subclass__(**kwargs)

    @t.final
    @t.override
    def _get_extensions(self, error: Exception) -> t.Mapping[str, object]:
        return {
            "domain": self.DOMAIN,
            "reason": self.REASON,
            "metadata": self._get_error_metadata(error),
        }


class AuthStarletteItemConflictPolicy(
    AuthItemConflictErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteItemInvalidPolicy(
    AuthItemInvalidErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteItemNotFoundPolicy(
    AuthItemNotFoundErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteGroupNotFoundPolicy(
    AuthGroupNotFoundErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteProfileNotFoundPolicy(
    AuthProfileNotFoundErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarlettePermissionsPolicy(
    AuthPermissionsErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteMethodNotFoundPolicy(
    AuthMethodNotFoundErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteMethodRefusedPolicy(
    AuthMethodRefusedErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteMethodDeniedPolicy(
    AuthMethodDeniedErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteMethodInvalidPolicy(
    AuthMethodInvalidErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteMethodUnsupportedPolicy(
    AuthMethodUnsupportedErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteAttemptNotFoundPolicy(
    AuthAttemptNotFoundErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteIdentityConflictPolicy(
    AuthIdentityConflictErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteSessionNotFoundPolicy(
    AuthSessionNotFoundErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteSessionExpiredPolicy(
    AuthSessionExpiredErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteOwnSessionNotFoundPolicy(
    AuthOwnSessionNotFoundErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarlettePasswordRefusedPolicy(
    AuthPasswordRefusedErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteSessionsLimitPolicy(
    AuthSessionsLimitErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteProofRequiredPolicy(
    AuthProofRequiredErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteProofNotConfiguredPolicy(
    AuthProofNotConfiguredErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteProofRefusedPolicy(
    AuthProofRefusedErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteProofLockedPolicy(
    AuthProofLockedErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteSignInRequiredPolicy(
    AuthSignInRequiredErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarlettePinInvalidPolicy(
    AuthPinInvalidErrorMixin, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteErrorsUnit(StarletteErrorsUnit):
    """
    The policies of the auth: the errors unit of Starlette takes it as a
    base, as that of gRPC takes ``AuthGrpcErrorsUnit``, the same statuses.
    """

    auth_item_conflict = Slot(AuthStarletteItemConflictPolicy)
    auth_item_invalid = Slot(AuthStarletteItemInvalidPolicy)
    auth_item_not_found = Slot(AuthStarletteItemNotFoundPolicy)
    auth_group_not_found = Slot(AuthStarletteGroupNotFoundPolicy)
    auth_profile_not_found = Slot(AuthStarletteProfileNotFoundPolicy)
    auth_permissions = Slot(AuthStarlettePermissionsPolicy)
    auth_method_not_found = Slot(AuthStarletteMethodNotFoundPolicy)
    auth_method_refused = Slot(AuthStarletteMethodRefusedPolicy)
    auth_method_denied = Slot(AuthStarletteMethodDeniedPolicy)
    auth_method_invalid = Slot(AuthStarletteMethodInvalidPolicy)
    auth_method_unsupported = Slot(AuthStarletteMethodUnsupportedPolicy)
    auth_attempt_not_found = Slot(AuthStarletteAttemptNotFoundPolicy)
    auth_identity_conflict = Slot(AuthStarletteIdentityConflictPolicy)
    auth_session_not_found = Slot(AuthStarletteSessionNotFoundPolicy)
    auth_session_expired = Slot(AuthStarletteSessionExpiredPolicy)
    auth_own_session_not_found = Slot(AuthStarletteOwnSessionNotFoundPolicy)
    auth_password_refused = Slot(AuthStarlettePasswordRefusedPolicy)
    auth_sessions_limit = Slot(AuthStarletteSessionsLimitPolicy)
    auth_proof_required = Slot(AuthStarletteProofRequiredPolicy)
    auth_proof_not_configured = Slot(AuthStarletteProofNotConfiguredPolicy)
    auth_proof_refused = Slot(AuthStarletteProofRefusedPolicy)
    auth_proof_locked = Slot(AuthStarletteProofLockedPolicy)
    auth_sign_in_required = Slot(AuthStarletteSignInRequiredPolicy)
    auth_pin_invalid = Slot(AuthStarlettePinInvalidPolicy)
