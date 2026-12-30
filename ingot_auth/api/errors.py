"""
The errors of the auth as the statuses of its contract, of no transport: an
exception, its code of ``google.rpc.Code``, its reason and the metadata of
its ``ErrorInfo``, in the domain ``ingot-auth``. The policies of gRPC and of
HTTP mix them in, each its own form, so that both transports tell alike.
"""

__all__ = (
    "BaseAuthStatus",
    "AuthAttemptNotFoundStatus",
    "AuthAttrInvalidStatus",
    "AuthAttrNotFoundStatus",
    "AuthAttrRefusedStatus",
    "AuthAttrValueInvalidStatus",
    "AuthContextInvalidStatus",
    "AuthGroupNotFoundStatus",
    "AuthIdentityConflictStatus",
    "AuthMethodDeniedStatus",
    "AuthMethodInvalidStatus",
    "AuthMethodNotFoundStatus",
    "AuthMethodRefusedStatus",
    "AuthMethodUnsupportedStatus",
    "AuthNotSignedInStatus",
    "AuthOwnSessionNotFoundStatus",
    "AuthPasswordRefusedStatus",
    "AuthPermissionsStatus",
    "AuthPinInvalidStatus",
    "AuthProfileNotFoundStatus",
    "AuthProofLockedStatus",
    "AuthProofNotConfiguredStatus",
    "AuthProofRefusedStatus",
    "AuthProofRequiredStatus",
    "AuthSessionExpiredStatus",
    "AuthSessionNotFoundStatus",
    "AuthSliceNotDeletableStatus",
    "AuthSliceNotFoundStatus",
    "AuthSessionsLimitStatus",
    "AuthSignInRequiredStatus",
    "AuthWriteConflictStatus",
)

import typing as t

from google.rpc import code_pb2
from ingots.defaults.operations import OperationPermissionsError

from ingot_auth.access.groups import AuthGroupError, AuthGroupNotFoundError
from ingot_auth.attrs import AuthAttrInvalidError
from ingot_auth.caches import AuthAttemptNotFoundError
from ingot_auth.callers import AuthNotSignedInError
from ingot_auth.contexts import AuthContextInvalidError
from ingot_auth.methods import (
    AuthMethodDeniedError,
    AuthMethodInvalidError,
    AuthMethodNotFoundError,
    AuthMethodRefusedError,
    AuthMethodUnsupportedError,
)
from ingot_auth.methods.password import AuthPasswordRefusedError
from ingot_auth.profiles.attrs import AuthAttrNotFoundError, AuthAttrRefusedError
from ingot_auth.sessions import (
    AuthOwnSessionNotFoundError,
    AuthSessionExpiredError,
    AuthSessionsLimitError,
)
from ingot_auth.step_up import (
    AuthProofLockedError,
    AuthProofNotConfiguredError,
    AuthProofRefusedError,
    AuthProofRequiredError,
    AuthSignInRequiredError,
)
from ingot_auth.step_up.pin import AuthPinInvalidError
from ingot_auth.storages import (
    AuthIdentityConflictError,
    AuthIdentityError,
    AuthProfileError,
    AuthProfileNotFoundError,
    AuthSessionNotFoundError,
    AuthSliceNotDeletableError,
    AuthSliceNotFoundError,
    AuthWriteConflictError,
)

from .attrs.errors import AuthAttrValueInvalidError
from .step_up import get_proof_names


class BaseAuthStatus:
    """
    The status of an exception of the auth, of :attr:`EXCEPTION` and its
    subclasses: :attr:`RPC_CODE` of ``google.rpc.Code``, :attr:`REASON`, in
    :attr:`DOMAIN`, the metadata of :meth:`_get_error_metadata`.
    """

    EXCEPTION: t.ClassVar[type[Exception]]
    RPC_CODE: t.ClassVar[int]
    REASON: t.ClassVar[str]
    DOMAIN: t.ClassVar[str] = "ingot-auth"

    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        """The metadata of the status: none here."""
        return {}


class AuthAttrInvalidStatus(BaseAuthStatus):
    """A value refused by its attribute: tells the attribute and why."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthAttrInvalidError
    RPC_CODE = code_pb2.INVALID_ARGUMENT
    REASON = "ATTR_INVALID"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        invalid = t.cast(AuthAttrInvalidError, error)
        return {"attr": invalid.attr, "reason": invalid.reason}


class AuthAttrValueInvalidStatus(BaseAuthStatus):
    """A message of a value of no kind: tells the name it is of."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthAttrValueInvalidError
    RPC_CODE = code_pb2.INVALID_ARGUMENT
    REASON = "ATTR_VALUE_INVALID"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"name": t.cast(AuthAttrValueInvalidError, error).name}


class AuthAttrNotFoundStatus(BaseAuthStatus):
    """No attribute of the profiles has the name: tells it."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthAttrNotFoundError
    RPC_CODE = code_pb2.NOT_FOUND
    REASON = "ATTR_NOT_FOUND"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"name": t.cast(AuthAttrNotFoundError, error).name}


class AuthAttrRefusedStatus(BaseAuthStatus):
    """
    A value breaks policies of its attribute: tells the attribute and the
    policies, separated by commas, in the order of their group.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthAttrRefusedError
    RPC_CODE = code_pb2.INVALID_ARGUMENT
    REASON = "ATTR_REFUSED"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        refused = t.cast(AuthAttrRefusedError, error)
        return {"attr": refused.attr, "policies": ",".join(refused.policies)}


class AuthContextInvalidStatus(BaseAuthStatus):
    """
    The values of a request refused by the context of their place: tells the
    context and the refusals, separated by commas, ``device: kind``.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthContextInvalidError
    RPC_CODE = code_pb2.INVALID_ARGUMENT
    REASON = "CONTEXT_INVALID"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        invalid = t.cast(AuthContextInvalidError, error)
        return {"context": invalid.place, "refused": ",".join(invalid.refused)}


class AuthGroupNotFoundStatus(BaseAuthStatus):
    """No group has the name: tells it."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthGroupNotFoundError
    RPC_CODE = code_pb2.NOT_FOUND
    REASON = "GROUP_NOT_FOUND"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"group": t.cast(AuthGroupError, error).name}


class AuthProfileNotFoundStatus(BaseAuthStatus):
    """No profile has the uid: tells it, to the administration it is for."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthProfileNotFoundError
    RPC_CODE = code_pb2.NOT_FOUND
    REASON = "PROFILE_NOT_FOUND"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"uid": t.cast(AuthProfileError, error).uid}


class AuthPermissionsStatus(BaseAuthStatus):
    EXCEPTION: t.ClassVar[type[Exception]] = OperationPermissionsError
    RPC_CODE = code_pb2.PERMISSION_DENIED
    REASON = "PERMISSION_DENIED"


class AuthMethodNotFoundStatus(BaseAuthStatus):
    """No method has the name: tells it."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthMethodNotFoundError
    RPC_CODE = code_pb2.NOT_FOUND
    REASON = "METHOD_NOT_FOUND"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"method": t.cast(AuthMethodNotFoundError, error).name}


class AuthMethodRefusedStatus(BaseAuthStatus):
    """
    The method refuses what it is given, a wrong secret or no such user
    alike: tells nothing more.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthMethodRefusedError
    RPC_CODE = code_pb2.UNAUTHENTICATED
    REASON = "METHOD_REFUSED"


class AuthMethodDeniedStatus(BaseAuthStatus):
    """The profile may not sign in by the method: tells the method."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthMethodDeniedError
    RPC_CODE = code_pb2.PERMISSION_DENIED
    REASON = "METHOD_DENIED"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"method": t.cast(AuthMethodDeniedError, error).name}


class AuthMethodInvalidStatus(BaseAuthStatus):
    """
    A field breaks policies of the method: tells the field and the policies,
    separated by commas, in the order of their group.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthMethodInvalidError
    RPC_CODE = code_pb2.INVALID_ARGUMENT
    REASON = "METHOD_INVALID"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        invalid = t.cast(AuthMethodInvalidError, error)
        return {"field": invalid.field, "policies": ",".join(invalid.policies)}


class AuthMethodUnsupportedStatus(BaseAuthStatus):
    """The method takes no part in the flow: tells the flow."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthMethodUnsupportedError
    RPC_CODE = code_pb2.FAILED_PRECONDITION
    REASON = "METHOD_UNSUPPORTED"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"flow": t.cast(AuthMethodUnsupportedError, error).flow}


class AuthAttemptNotFoundStatus(BaseAuthStatus):
    """
    No attempt waits under the id of an answer: none was, it expired, it is
    over, or it is of another flow. The client starts again.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthAttemptNotFoundError
    RPC_CODE = code_pb2.NOT_FOUND
    REASON = "ATTEMPT_NOT_FOUND"


class AuthIdentityConflictStatus(BaseAuthStatus):
    """
    The identifier is bound already, told on a sign-up as the user picks
    another: tells its kind, never the identifier.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthIdentityConflictError
    RPC_CODE = code_pb2.ALREADY_EXISTS
    REASON = "IDENTITY_CONFLICT"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"kind": t.cast(AuthIdentityError, error).kind}


class AuthSessionNotFoundStatus(BaseAuthStatus):
    """
    No open session has the token of a call: the client signs in again. Tells
    nothing of the token.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthSessionNotFoundError
    RPC_CODE = code_pb2.UNAUTHENTICATED
    REASON = "SESSION_NOT_FOUND"


class AuthSessionExpiredStatus(BaseAuthStatus):
    """The session of the token of a call expired: tells the reason it closed."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthSessionExpiredError
    RPC_CODE = code_pb2.UNAUTHENTICATED
    REASON = "SESSION_EXPIRED"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"reason": t.cast(AuthSessionExpiredError, error).reason.value}


class AuthNotSignedInStatus(BaseAuthStatus):
    """
    An operation on the caller's own, run by one of no session, which the
    permissions let through: a caller of the application's own.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthNotSignedInError
    RPC_CODE = code_pb2.UNAUTHENTICATED
    REASON = "NOT_SIGNED_IN"


class AuthOwnSessionNotFoundStatus(BaseAuthStatus):
    """
    No open session of the caller has the id: its own, closed or never one,
    or of another. The caller stays signed in, the session is not found.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthOwnSessionNotFoundError
    RPC_CODE = code_pb2.NOT_FOUND
    REASON = "OWN_SESSION_NOT_FOUND"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"session_uid": t.cast(AuthOwnSessionNotFoundError, error).session_uid}


class AuthPasswordRefusedStatus(BaseAuthStatus):
    """
    A change of the password refused, the old one wrong: not a session gone,
    so that a client does not sign its user out. Tells nothing more.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthPasswordRefusedError
    RPC_CODE = code_pb2.PERMISSION_DENIED
    REASON = "PASSWORD_REFUSED"


class AuthSessionsLimitStatus(BaseAuthStatus):
    """
    A sign-in refused over the limit of the sessions of the profile: the user
    signs out of another first. Tells how many are open.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthSessionsLimitError
    RPC_CODE = code_pb2.RESOURCE_EXHAUSTED
    REASON = "SESSIONS_LIMIT"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"count": str(t.cast(AuthSessionsLimitError, error).count)}


class AuthProofRequiredStatus(BaseAuthStatus):
    """
    A protected operation called with no proof, or of a kind not accepted:
    not a session gone. Tells ``accepted``, the fields of the kinds its
    guard accepts, by commas, as those of an operation proved otherwise are
    not in the metadata.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthProofRequiredError
    RPC_CODE = code_pb2.PERMISSION_DENIED
    REASON = "PROOF_REQUIRED"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        kinds = t.cast(AuthProofRequiredError, error).accepted
        return {"accepted": ",".join(get_proof_names(kinds))}


class AuthProofNotConfiguredStatus(BaseAuthStatus):
    """
    A proof of a kind the caller has not set up: the client reads the
    profile again. Tells ``kind``, its field.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthProofNotConfiguredError
    RPC_CODE = code_pb2.PERMISSION_DENIED
    REASON = "PROOF_NOT_CONFIGURED"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        kind = t.cast(AuthProofNotConfiguredError, error).kind
        return {"kind": ",".join(get_proof_names((kind,)))}


class AuthProofRefusedStatus(BaseAuthStatus):
    """A wrong proof: the client asks again. Tells nothing more."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthProofRefusedError
    RPC_CODE = code_pb2.PERMISSION_DENIED
    REASON = "PROOF_REFUSED"


class AuthProofLockedStatus(BaseAuthStatus):
    """
    A proof of a kind locked after its failures, a PIN: the client leads to
    set it again, or to another kind. Tells ``kind``, its field.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthProofLockedError
    RPC_CODE = code_pb2.PERMISSION_DENIED
    REASON = "PROOF_LOCKED"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        kind = t.cast(AuthProofLockedError, error).kind
        return {"kind": ",".join(get_proof_names((kind,)))}


class AuthSignInRequiredStatus(BaseAuthStatus):
    """
    The setup of a kind past the minutes after the sign-in, no proof given:
    the user signs in again; not a session gone, so not 401.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthSignInRequiredError
    RPC_CODE = code_pb2.PERMISSION_DENIED
    REASON = "SIGN_IN_REQUIRED"


class AuthPinInvalidStatus(BaseAuthStatus):
    """A new PIN breaks policies: tells them, by commas, never the PIN."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthPinInvalidError
    RPC_CODE = code_pb2.INVALID_ARGUMENT
    REASON = "PIN_INVALID"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"policies": ",".join(t.cast(AuthPinInvalidError, error).policies)}


class AuthSliceNotFoundStatus(BaseAuthStatus):
    """No slice of an archive has the uid: tells it."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthSliceNotFoundError
    RPC_CODE = code_pb2.NOT_FOUND
    REASON = "SLICE_NOT_FOUND"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"uid": t.cast(AuthSliceNotFoundError, error).uid}


class AuthSliceNotDeletableStatus(BaseAuthStatus):
    """A slice not the oldest, or not ended, is deleted: tells it."""

    EXCEPTION: t.ClassVar[type[Exception]] = AuthSliceNotDeletableError
    RPC_CODE = code_pb2.FAILED_PRECONDITION
    REASON = "SLICE_NOT_DELETABLE"

    @t.override
    def _get_error_metadata(self, error: Exception) -> dict[str, str]:
        return {"uid": t.cast(AuthSliceNotDeletableError, error).uid}


class AuthWriteConflictStatus(BaseAuthStatus):
    """
    Another request was changing the same, and nothing of this one is kept:
    the client sends it again, a flow from its start.
    """

    EXCEPTION: t.ClassVar[type[Exception]] = AuthWriteConflictError
    RPC_CODE = code_pb2.ABORTED
    REASON = "WRITE_CONFLICT"
