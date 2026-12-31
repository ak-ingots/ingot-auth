"""
The problems of the exceptions of the auth over HTTP: the statuses of the
contract, as problems of RFC 9457.
"""

__all__ = (
    "AuthStarletteContextInvalidPolicy",
    "AuthStarletteAttrInvalidPolicy",
    "AuthStarletteAttrValueInvalidPolicy",
    "AuthStarletteAttrNotFoundPolicy",
    "AuthStarletteAttrRefusedPolicy",
    "AuthStarlettePinInvalidPolicy",
    "AuthStarletteProofLockedPolicy",
    "AuthStarletteSignInRequiredPolicy",
    "AuthStarletteWriteConflictPolicy",
    "AuthStarletteProofNotConfiguredPolicy",
    "AuthStarletteProofRefusedPolicy",
    "AuthStarletteProofRequiredPolicy",
    "AuthStarletteErrorsUnit",
    "AuthStarletteAttemptNotFoundPolicy",
    "AuthStarletteGroupNotFoundPolicy",
    "AuthStarletteIdentityConflictPolicy",
    "AuthStarletteMethodDeniedPolicy",
    "AuthStarletteMethodInvalidPolicy",
    "AuthStarletteMethodNotFoundPolicy",
    "AuthStarletteMethodRefusedPolicy",
    "AuthStarletteMethodUnsupportedPolicy",
    "AuthStarletteNotSignedInPolicy",
    "AuthStarletteOwnSessionNotFoundPolicy",
    "AuthStarlettePasswordRefusedPolicy",
    "AuthStarlettePermissionsPolicy",
    "AuthStarletteProfileNotFoundPolicy",
    "AuthStarletteSessionExpiredPolicy",
    "AuthStarletteSessionNotFoundPolicy",
    "AuthStarletteSliceNotDeletablePolicy",
    "AuthStarletteSliceNotFoundPolicy",
    "AuthStarletteSessionsLimitPolicy",
    "BaseAuthStarletteErrorPolicy",
)

import typing as t

from ingot_starlette.contrib.protobuf import get_http_status
from ingot_starlette.starlette.errors import (
    BaseStaticStarletteErrorPolicy,
    PermissionsStarletteErrorPolicy,
    StarletteErrorsUnit,
)
from ingots.defaults.operations import OperationPermissionsError
from ingots.puer import Slot

from ingot_auth.api.errors import (
    AuthAttemptNotFoundStatus,
    AuthAttrInvalidStatus,
    AuthAttrNotFoundStatus,
    AuthAttrRefusedStatus,
    AuthAttrValueInvalidStatus,
    AuthContextInvalidStatus,
    AuthGroupNotFoundStatus,
    AuthIdentityConflictStatus,
    AuthMethodDeniedStatus,
    AuthMethodInvalidStatus,
    AuthMethodNotFoundStatus,
    AuthMethodRefusedStatus,
    AuthMethodUnsupportedStatus,
    AuthNotSignedInStatus,
    AuthOwnSessionNotFoundStatus,
    AuthPasswordRefusedStatus,
    AuthPermissionsStatus,
    AuthPinInvalidStatus,
    AuthProfileNotFoundStatus,
    AuthProofLockedStatus,
    AuthProofNotConfiguredStatus,
    AuthProofRefusedStatus,
    AuthProofRequiredStatus,
    AuthSessionExpiredStatus,
    AuthSessionNotFoundStatus,
    AuthSessionsLimitStatus,
    AuthSignInRequiredStatus,
    AuthSliceNotDeletableStatus,
    AuthSliceNotFoundStatus,
    AuthWriteConflictStatus,
    BaseAuthStatus,
)


class BaseAuthStarletteErrorPolicy(BaseAuthStatus, BaseStaticStarletteErrorPolicy):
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


class AuthStarletteAttrInvalidPolicy(
    AuthAttrInvalidStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteAttrValueInvalidPolicy(
    AuthAttrValueInvalidStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteAttrNotFoundPolicy(
    AuthAttrNotFoundStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteAttrRefusedPolicy(
    AuthAttrRefusedStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteContextInvalidPolicy(
    AuthContextInvalidStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteGroupNotFoundPolicy(
    AuthGroupNotFoundStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteProfileNotFoundPolicy(
    AuthProfileNotFoundStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarlettePermissionsPolicy(
    AuthPermissionsStatus,
    BaseAuthStarletteErrorPolicy,
    PermissionsStarletteErrorPolicy,
):
    EXCEPTION = OperationPermissionsError


class AuthStarletteMethodNotFoundPolicy(
    AuthMethodNotFoundStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteMethodRefusedPolicy(
    AuthMethodRefusedStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteMethodDeniedPolicy(
    AuthMethodDeniedStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteMethodInvalidPolicy(
    AuthMethodInvalidStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteMethodUnsupportedPolicy(
    AuthMethodUnsupportedStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteAttemptNotFoundPolicy(
    AuthAttemptNotFoundStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteIdentityConflictPolicy(
    AuthIdentityConflictStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteSessionNotFoundPolicy(
    AuthSessionNotFoundStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteSessionExpiredPolicy(
    AuthSessionExpiredStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteNotSignedInPolicy(
    AuthNotSignedInStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteOwnSessionNotFoundPolicy(
    AuthOwnSessionNotFoundStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarlettePasswordRefusedPolicy(
    AuthPasswordRefusedStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteSessionsLimitPolicy(
    AuthSessionsLimitStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteProofRequiredPolicy(
    AuthProofRequiredStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteProofNotConfiguredPolicy(
    AuthProofNotConfiguredStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteProofRefusedPolicy(
    AuthProofRefusedStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteProofLockedPolicy(
    AuthProofLockedStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteSignInRequiredPolicy(
    AuthSignInRequiredStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarlettePinInvalidPolicy(AuthPinInvalidStatus, BaseAuthStarletteErrorPolicy):
    pass


class AuthStarletteSliceNotFoundPolicy(
    AuthSliceNotFoundStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteSliceNotDeletablePolicy(
    AuthSliceNotDeletableStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteWriteConflictPolicy(
    AuthWriteConflictStatus, BaseAuthStarletteErrorPolicy
):
    pass


class AuthStarletteErrorsUnit(StarletteErrorsUnit):
    """
    The policies of the auth: the errors unit of Starlette takes it as a
    base, as that of gRPC takes ``AuthGrpcErrorsUnit``, the same statuses.
    """

    auth_attr_invalid = Slot(AuthStarletteAttrInvalidPolicy)
    auth_attr_value_invalid = Slot(AuthStarletteAttrValueInvalidPolicy)
    auth_attr_not_found = Slot(AuthStarletteAttrNotFoundPolicy)
    auth_context_invalid = Slot(AuthStarletteContextInvalidPolicy)
    auth_attr_refused = Slot(AuthStarletteAttrRefusedPolicy)
    auth_group_not_found = Slot(AuthStarletteGroupNotFoundPolicy)
    auth_profile_not_found = Slot(AuthStarletteProfileNotFoundPolicy)
    permissions = Slot(AuthStarlettePermissionsPolicy)
    auth_method_not_found = Slot(AuthStarletteMethodNotFoundPolicy)
    auth_method_refused = Slot(AuthStarletteMethodRefusedPolicy)
    auth_method_denied = Slot(AuthStarletteMethodDeniedPolicy)
    auth_method_invalid = Slot(AuthStarletteMethodInvalidPolicy)
    auth_method_unsupported = Slot(AuthStarletteMethodUnsupportedPolicy)
    auth_attempt_not_found = Slot(AuthStarletteAttemptNotFoundPolicy)
    auth_identity_conflict = Slot(AuthStarletteIdentityConflictPolicy)
    auth_session_not_found = Slot(AuthStarletteSessionNotFoundPolicy)
    auth_session_expired = Slot(AuthStarletteSessionExpiredPolicy)
    auth_not_signed_in = Slot(AuthStarletteNotSignedInPolicy)
    auth_own_session_not_found = Slot(AuthStarletteOwnSessionNotFoundPolicy)
    auth_password_refused = Slot(AuthStarlettePasswordRefusedPolicy)
    auth_sessions_limit = Slot(AuthStarletteSessionsLimitPolicy)
    auth_proof_required = Slot(AuthStarletteProofRequiredPolicy)
    auth_proof_not_configured = Slot(AuthStarletteProofNotConfiguredPolicy)
    auth_proof_refused = Slot(AuthStarletteProofRefusedPolicy)
    auth_proof_locked = Slot(AuthStarletteProofLockedPolicy)
    auth_sign_in_required = Slot(AuthStarletteSignInRequiredPolicy)
    auth_write_conflict = Slot(AuthStarletteWriteConflictPolicy)
    auth_pin_invalid = Slot(AuthStarlettePinInvalidPolicy)
    auth_slice_not_deletable = Slot(AuthStarletteSliceNotDeletablePolicy)
    auth_slice_not_found = Slot(AuthStarletteSliceNotFoundPolicy)
