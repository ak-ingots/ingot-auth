"""The statuses of the exceptions of the auth, over gRPC: those of the contract."""

__all__ = (
    "AuthGrpcContextInvalidPolicy",
    "AuthGrpcAttrInvalidPolicy",
    "AuthGrpcAttrValueInvalidPolicy",
    "AuthGrpcAttrNotFoundPolicy",
    "AuthGrpcAttrRefusedPolicy",
    "AuthGrpcPinInvalidPolicy",
    "AuthGrpcSliceNotDeletablePolicy",
    "AuthGrpcSliceNotFoundPolicy",
    "AuthGrpcProofLockedPolicy",
    "AuthGrpcSignInRequiredPolicy",
    "AuthGrpcWriteConflictPolicy",
    "AuthGrpcProofNotConfiguredPolicy",
    "AuthGrpcProofRefusedPolicy",
    "AuthGrpcProofRequiredPolicy",
    "AuthGrpcErrorsUnit",
    "AuthGrpcAttemptNotFoundPolicy",
    "AuthGrpcGroupNotFoundPolicy",
    "AuthGrpcIdentityConflictPolicy",
    "AuthGrpcMethodDeniedPolicy",
    "AuthGrpcMethodInvalidPolicy",
    "AuthGrpcMethodNotFoundPolicy",
    "AuthGrpcMethodRefusedPolicy",
    "AuthGrpcMethodUnsupportedPolicy",
    "AuthGrpcNotSignedInPolicy",
    "AuthGrpcOwnSessionNotFoundPolicy",
    "AuthGrpcPasswordRefusedPolicy",
    "AuthGrpcPermissionsPolicy",
    "AuthGrpcProfileNotFoundPolicy",
    "AuthGrpcSessionExpiredPolicy",
    "AuthGrpcSessionNotFoundPolicy",
    "AuthGrpcSessionsLimitPolicy",
    "BaseAuthGrpcErrorPolicy",
)

import typing as t

import grpc
from ingot_grpcio.grpc.errors import (
    BaseStaticGrpcErrorPolicy,
    GrpcErrorsUnit,
    PermissionsGrpcErrorPolicy,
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

# the codes of gRPC by their numbers, those of google.rpc.Code
_GRPC_CODES: t.Final = {code.value[0]: code for code in grpc.StatusCode}


class BaseAuthGrpcErrorPolicy(BaseAuthStatus, BaseStaticGrpcErrorPolicy):
    """
    A policy of an exception of the auth over gRPC: the status of its
    mixin of the contract, its code that of gRPC of the same number.
    """

    @t.override
    @classmethod
    def __init_subclass__(cls, **kwargs: t.Any) -> None:
        if hasattr(cls, "RPC_CODE"):
            cls.CODE = _GRPC_CODES[cls.RPC_CODE]
        super().__init_subclass__(**kwargs)

    @t.final
    @t.override
    def _get_metadata(self, error: Exception) -> dict[str, str]:
        return self._get_error_metadata(error)


class AuthGrpcAttrInvalidPolicy(AuthAttrInvalidStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcAttrValueInvalidPolicy(
    AuthAttrValueInvalidStatus, BaseAuthGrpcErrorPolicy
):
    pass


class AuthGrpcAttrNotFoundPolicy(AuthAttrNotFoundStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcAttrRefusedPolicy(AuthAttrRefusedStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcContextInvalidPolicy(AuthContextInvalidStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcGroupNotFoundPolicy(AuthGroupNotFoundStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcProfileNotFoundPolicy(AuthProfileNotFoundStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcPermissionsPolicy(
    AuthPermissionsStatus, BaseAuthGrpcErrorPolicy, PermissionsGrpcErrorPolicy
):
    EXCEPTION = OperationPermissionsError


class AuthGrpcMethodNotFoundPolicy(AuthMethodNotFoundStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcMethodRefusedPolicy(AuthMethodRefusedStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcMethodDeniedPolicy(AuthMethodDeniedStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcMethodInvalidPolicy(AuthMethodInvalidStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcMethodUnsupportedPolicy(
    AuthMethodUnsupportedStatus, BaseAuthGrpcErrorPolicy
):
    pass


class AuthGrpcAttemptNotFoundPolicy(AuthAttemptNotFoundStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcIdentityConflictPolicy(
    AuthIdentityConflictStatus, BaseAuthGrpcErrorPolicy
):
    pass


class AuthGrpcSessionNotFoundPolicy(AuthSessionNotFoundStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcSessionExpiredPolicy(AuthSessionExpiredStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcNotSignedInPolicy(AuthNotSignedInStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcOwnSessionNotFoundPolicy(
    AuthOwnSessionNotFoundStatus, BaseAuthGrpcErrorPolicy
):
    pass


class AuthGrpcPasswordRefusedPolicy(AuthPasswordRefusedStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcSessionsLimitPolicy(AuthSessionsLimitStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcProofRequiredPolicy(AuthProofRequiredStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcProofNotConfiguredPolicy(
    AuthProofNotConfiguredStatus, BaseAuthGrpcErrorPolicy
):
    pass


class AuthGrpcProofRefusedPolicy(AuthProofRefusedStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcProofLockedPolicy(AuthProofLockedStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcSignInRequiredPolicy(AuthSignInRequiredStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcPinInvalidPolicy(AuthPinInvalidStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcSliceNotFoundPolicy(AuthSliceNotFoundStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcSliceNotDeletablePolicy(
    AuthSliceNotDeletableStatus, BaseAuthGrpcErrorPolicy
):
    pass


class AuthGrpcWriteConflictPolicy(AuthWriteConflictStatus, BaseAuthGrpcErrorPolicy):
    pass


class AuthGrpcErrorsUnit(GrpcErrorsUnit):
    """The policies of the auth: the errors unit of the gRPC takes it as a base."""

    auth_attr_invalid = Slot(AuthGrpcAttrInvalidPolicy)
    auth_attr_value_invalid = Slot(AuthGrpcAttrValueInvalidPolicy)
    auth_attr_not_found = Slot(AuthGrpcAttrNotFoundPolicy)
    auth_context_invalid = Slot(AuthGrpcContextInvalidPolicy)
    auth_attr_refused = Slot(AuthGrpcAttrRefusedPolicy)
    auth_group_not_found = Slot(AuthGrpcGroupNotFoundPolicy)
    auth_profile_not_found = Slot(AuthGrpcProfileNotFoundPolicy)
    permissions = Slot(AuthGrpcPermissionsPolicy)
    auth_method_not_found = Slot(AuthGrpcMethodNotFoundPolicy)
    auth_method_refused = Slot(AuthGrpcMethodRefusedPolicy)
    auth_method_denied = Slot(AuthGrpcMethodDeniedPolicy)
    auth_method_invalid = Slot(AuthGrpcMethodInvalidPolicy)
    auth_method_unsupported = Slot(AuthGrpcMethodUnsupportedPolicy)
    auth_attempt_not_found = Slot(AuthGrpcAttemptNotFoundPolicy)
    auth_identity_conflict = Slot(AuthGrpcIdentityConflictPolicy)
    auth_session_not_found = Slot(AuthGrpcSessionNotFoundPolicy)
    auth_session_expired = Slot(AuthGrpcSessionExpiredPolicy)
    auth_not_signed_in = Slot(AuthGrpcNotSignedInPolicy)
    auth_own_session_not_found = Slot(AuthGrpcOwnSessionNotFoundPolicy)
    auth_password_refused = Slot(AuthGrpcPasswordRefusedPolicy)
    auth_sessions_limit = Slot(AuthGrpcSessionsLimitPolicy)
    auth_proof_required = Slot(AuthGrpcProofRequiredPolicy)
    auth_proof_not_configured = Slot(AuthGrpcProofNotConfiguredPolicy)
    auth_proof_refused = Slot(AuthGrpcProofRefusedPolicy)
    auth_proof_locked = Slot(AuthGrpcProofLockedPolicy)
    auth_sign_in_required = Slot(AuthGrpcSignInRequiredPolicy)
    auth_write_conflict = Slot(AuthGrpcWriteConflictPolicy)
    auth_pin_invalid = Slot(AuthGrpcPinInvalidPolicy)
    auth_slice_not_deletable = Slot(AuthGrpcSliceNotDeletablePolicy)
    auth_slice_not_found = Slot(AuthGrpcSliceNotFoundPolicy)
