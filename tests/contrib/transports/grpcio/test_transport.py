"""What the transport adds: the token, the peer, the statuses of the errors."""

import unittest
from unittest import mock

import grpc
from ingot_grpcio.grpc.errors import GrpcError
from ingots.defaults.operations import OperationPermissionsError

from ingot_auth.access.groups import AuthGroupNotFoundError
from ingot_auth.api.attrs.errors import AuthAttrValueInvalidError
from ingot_auth.api.profiles.v1 import profiles_pb2
from ingot_auth.api.sessions.v1 import sessions_pb2
from ingot_auth.api.step_up.pin.v1 import pin_pb2
from ingot_auth.attrs import AuthAttrInvalidError
from ingot_auth.caches import AuthAttemptNotFoundError
from ingot_auth.callers import AuthNotSignedInError
from ingot_auth.contexts import AuthContextInvalidError
from ingot_auth.contrib.transports.grpcio.base import get_bearer_token, get_peer_ip
from ingot_auth.contrib.transports.grpcio.challenges import build_challenge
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
    AuthPasswordProof,
    AuthProofLockedError,
    AuthProofNotConfiguredError,
    AuthProofRefusedError,
    AuthProofRequiredError,
    AuthSignInRequiredError,
)
from ingot_auth.step_up.pin import AuthPinInvalidError, AuthPinProof
from ingot_auth.storages import (
    AuthIdentityConflictError,
    AuthProfileNotFoundError,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
    AuthSliceNotDeletableError,
    AuthSliceNotFoundError,
    AuthWriteConflictError,
)

from .fixtures import PASSWORD, GrpcTestCase, TstProject
from tests import OWN

IDLE = AuthSessionCloseReason.EXPIRED_IDLE
# each policy of the auth, an exception of it, and its status: whether the
# client is to sign in again, UNAUTHENTICATED, or not, and what it is told
STATUSES: tuple[tuple[str, Exception, grpc.StatusCode, str, dict[str, str]], ...] = (
    (
        "auth_attr_invalid",
        AuthAttrInvalidError.for_kind("app.level", "int"),
        grpc.StatusCode.INVALID_ARGUMENT,
        "ATTR_INVALID",
        {"attr": "app.level", "reason": "kind"},
    ),
    (
        "auth_attr_value_invalid",
        AuthAttrValueInvalidError.for_name("app.level"),
        grpc.StatusCode.INVALID_ARGUMENT,
        "ATTR_VALUE_INVALID",
        {"name": "app.level"},
    ),
    (
        "auth_attr_not_found",
        AuthAttrNotFoundError.for_name("app.level"),
        grpc.StatusCode.NOT_FOUND,
        "ATTR_NOT_FOUND",
        {"name": "app.level"},
    ),
    (
        "auth_context_invalid",
        AuthContextInvalidError.for_refused("app.context", ("a: kind", "b: unknown")),
        grpc.StatusCode.INVALID_ARGUMENT,
        "CONTEXT_INVALID",
        {"context": "app.context", "refused": "a: kind,b: unknown"},
    ),
    (
        "auth_attr_refused",
        AuthAttrRefusedError.for_policies("app.name", ("no_darn", "length")),
        grpc.StatusCode.INVALID_ARGUMENT,
        "ATTR_REFUSED",
        {"attr": "app.name", "policies": "no_darn,length"},
    ),
    (
        "auth_group_not_found",
        AuthGroupNotFoundError.for_name("guests"),
        grpc.StatusCode.NOT_FOUND,
        "GROUP_NOT_FOUND",
        {"group": "guests"},
    ),
    (
        "auth_profile_not_found",
        AuthProfileNotFoundError.for_uid("a1"),
        grpc.StatusCode.NOT_FOUND,
        "PROFILE_NOT_FOUND",
        {"uid": "a1"},
    ),
    (
        "auth_method_not_found",
        AuthMethodNotFoundError.for_name("nickname"),
        grpc.StatusCode.NOT_FOUND,
        "METHOD_NOT_FOUND",
        {"method": "nickname"},
    ),
    (
        "auth_method_refused",
        AuthMethodRefusedError.create(),
        grpc.StatusCode.UNAUTHENTICATED,
        "METHOD_REFUSED",
        {},
    ),
    (
        "auth_method_denied",
        AuthMethodDeniedError.for_name("nickname"),
        grpc.StatusCode.PERMISSION_DENIED,
        "METHOD_DENIED",
        {"method": "nickname"},
    ),
    (
        "auth_method_invalid",
        AuthMethodInvalidError.for_field("password", ("length", "chars")),
        grpc.StatusCode.INVALID_ARGUMENT,
        "METHOD_INVALID",
        {"field": "password", "policies": "length,chars"},
    ),
    (
        "auth_method_unsupported",
        AuthMethodUnsupportedError.for_flow("sign_up"),
        grpc.StatusCode.FAILED_PRECONDITION,
        "METHOD_UNSUPPORTED",
        {"flow": "sign_up"},
    ),
    (
        "auth_attempt_not_found",
        AuthAttemptNotFoundError.create(),
        grpc.StatusCode.NOT_FOUND,
        "ATTEMPT_NOT_FOUND",
        {},
    ),
    (
        "auth_identity_conflict",
        AuthIdentityConflictError.for_kind("nickname"),
        grpc.StatusCode.ALREADY_EXISTS,
        "IDENTITY_CONFLICT",
        {"kind": "nickname"},
    ),
    (
        "auth_session_not_found",
        AuthSessionNotFoundError.for_token(),
        grpc.StatusCode.UNAUTHENTICATED,
        "SESSION_NOT_FOUND",
        {},
    ),
    (
        "auth_session_expired",
        AuthSessionExpiredError.for_reason(IDLE),
        grpc.StatusCode.UNAUTHENTICATED,
        "SESSION_EXPIRED",
        {"reason": "expired_idle"},
    ),
    (
        "auth_not_signed_in",
        AuthNotSignedInError.for_uid("shop"),
        grpc.StatusCode.UNAUTHENTICATED,
        "NOT_SIGNED_IN",
        {},
    ),
    (
        "auth_own_session_not_found",
        AuthOwnSessionNotFoundError.for_uid("s1"),
        grpc.StatusCode.NOT_FOUND,
        "OWN_SESSION_NOT_FOUND",
        {"session_uid": "s1"},
    ),
    (
        "auth_password_refused",
        AuthPasswordRefusedError.create(),
        grpc.StatusCode.PERMISSION_DENIED,
        "PASSWORD_REFUSED",
        {},
    ),
    (
        "auth_sessions_limit",
        AuthSessionsLimitError.for_count(3),
        grpc.StatusCode.RESOURCE_EXHAUSTED,
        "SESSIONS_LIMIT",
        {"count": "3"},
    ),
    (
        "auth_proof_required",
        AuthProofRequiredError.for_kinds((AuthPasswordProof, AuthPinProof)),
        grpc.StatusCode.PERMISSION_DENIED,
        "PROOF_REQUIRED",
        {"accepted": "password,pin"},
    ),
    (
        "auth_proof_not_configured",
        AuthProofNotConfiguredError.for_kind(AuthPasswordProof),
        grpc.StatusCode.PERMISSION_DENIED,
        "PROOF_NOT_CONFIGURED",
        {"kind": "password"},
    ),
    (
        "auth_proof_refused",
        AuthProofRefusedError.for_kind(AuthPasswordProof),
        grpc.StatusCode.PERMISSION_DENIED,
        "PROOF_REFUSED",
        {},
    ),
    (
        "auth_proof_locked",
        AuthProofLockedError.for_kind(AuthPinProof),
        grpc.StatusCode.PERMISSION_DENIED,
        "PROOF_LOCKED",
        {"kind": "pin"},
    ),
    (
        "auth_sign_in_required",
        AuthSignInRequiredError.create(),
        grpc.StatusCode.PERMISSION_DENIED,
        "SIGN_IN_REQUIRED",
        {},
    ),
    (
        "auth_write_conflict",
        AuthWriteConflictError.create(),
        grpc.StatusCode.ABORTED,
        "WRITE_CONFLICT",
        {},
    ),
    (
        "auth_pin_invalid",
        AuthPinInvalidError.for_policies(("digits", "length")),
        grpc.StatusCode.INVALID_ARGUMENT,
        "PIN_INVALID",
        {"policies": "digits,length"},
    ),
    (
        "auth_slice_not_deletable",
        AuthSliceNotDeletableError.for_uid("202611010000"),
        grpc.StatusCode.FAILED_PRECONDITION,
        "SLICE_NOT_DELETABLE",
        {"uid": "202611010000"},
    ),
    (
        "auth_slice_not_found",
        AuthSliceNotFoundError.for_uid("202611010000"),
        grpc.StatusCode.NOT_FOUND,
        "SLICE_NOT_FOUND",
        {"uid": "202611010000"},
    ),
)


class PartsTestCase(unittest.TestCase):
    def test_the_token_is_that_of_the_header_of_the_bearer_scheme(self) -> None:
        for metadata, token in (
            (None, None),
            ((("x-trace", "Bearer x"), ("authorization", "bearer abc")), "abc"),
            ((("authorization", "Basic abc"),), None),
            ((("authorization", b"Bearer abc"),), None),
        ):
            with self.subTest(metadata=metadata):
                self.assertEqual(get_bearer_token(metadata), token)

    def test_the_ip_is_that_of_the_peer_if_it_has_one(self) -> None:
        for peer, ip in (
            ("ipv4:10.0.0.1:5000", "10.0.0.1"),
            ("ipv6:[2001:db8::1]:5000", "2001:db8::1"),
            ("ipv6:%5B2001:db8::1%5D:5000", "2001:db8::1"),
            ("ipv6:[::ffff:10.0.0.1]:5000", "10.0.0.1"),
            ("unix:/run/app.sock", None),
            ("ipv4:nowhere:5000", None),
            ("", None),
        ):
            with self.subTest(peer=peer):
                context = mock.Mock(**{"peer.return_value": peer})
                self.assertEqual(get_peer_ip(context), ip)

    def test_a_challenge_with_no_message_is_refused(self) -> None:
        with self.assertRaisesRegex(TypeError, "no message of a challenge str"):
            build_challenge("x", "a code")

    def test_every_error_of_the_auth_has_its_status(self) -> None:
        project = TstProject()
        errors_unit = project.grpc.errors
        self.assertEqual(
            {
                name
                for name, _ in type(errors_unit).slots_iter()
                if name.startswith("auth_")
            },
            {name for name, *_ in STATUSES},
        )
        for name, error, code, reason, metadata in STATUSES:
            with self.subTest(name):
                policy = getattr(errors_unit, name)
                told = GrpcError.from_status(policy.encode(error))
                self.assertEqual(
                    (told.code, told.domain, told.reason, told.metadata),
                    (code, "ingot-auth", reason, metadata),
                )

    def test_a_refused_permission_names_no_caller(self) -> None:
        project = TstProject()
        policy = project.grpc.errors.permissions
        error = OperationPermissionsError("alice lacks the permissions")
        told = GrpcError.from_status(policy.encode(error))
        self.assertEqual(
            (told.code, told.domain, told.reason, told.message),
            (
                grpc.StatusCode.PERMISSION_DENIED,
                "ingot-auth",
                "PERMISSION_DENIED",
                "permission denied",
            ),
        )


class CallsTestCase(GrpcTestCase):
    async def test_a_call_runs_for_the_caller_of_its_token(self) -> None:
        client = await self.connect()
        alice = await self.add_user("alice")
        request = profiles_pb2.GetOwnProfileRequest()
        profile = await client.auth_profiles.GetOwnProfile(
            request, metadata=alice.bearer
        )
        self.assertLessEqual(OWN.items(), dict(profile.permissions).items())
        token = alice.bearer[0][1].removeprefix("Bearer ")
        for metadata, code, reason in (
            (
                [("authorization", "Bearer s3cret-unknown")],
                grpc.StatusCode.UNAUTHENTICATED,
                "SESSION_NOT_FOUND",
            ),
            # no token told, or not as one: the caller of the auth, who may not
            ([], grpc.StatusCode.PERMISSION_DENIED, "PERMISSION_DENIED"),
            (
                [("authorization", f"Basic {token}")],
                grpc.StatusCode.PERMISSION_DENIED,
                "PERMISSION_DENIED",
            ),
            (
                [("x-token", f"Bearer {token}")],
                grpc.StatusCode.PERMISSION_DENIED,
                "PERMISSION_DENIED",
            ),
        ):
            with self.subTest(metadata=metadata):
                call = client.auth_profiles.GetOwnProfile(request, metadata=metadata)
                error = await self.assert_refused(call, code, reason)
                self.assertNotIn("s3cret", str(error.status))

    async def test_a_fault_of_the_storage_tells_the_client_nothing(self) -> None:
        client = await self.connect()
        alice = await self.add_user("alice")
        fault = OSError("mongodb://user:s3cret@host")
        sessions = type(self.project.auth.storage.sessions)
        # while the caller is formed, then while the operation runs
        for metadata, hook in (
            ([("authorization", "Bearer unknown")], "_find"),
            (alice.bearer, "_get_open"),
        ):
            with (
                self.subTest(hook),
                mock.patch.object(sessions, hook, side_effect=fault),
                self.assertLogs("ingot_grpcio", "ERROR"),
            ):
                call = client.auth_sessions.ListOwnSessions(
                    sessions_pb2.ListOwnSessionsRequest(), metadata=metadata
                )
                error = await self.assert_refused(
                    call, grpc.StatusCode.INTERNAL, "INTERNAL"
                )
                self.assertNotIn("s3cret", str(error.status))

    async def test_no_log_tells_a_token_a_password_or_a_pin(self) -> None:
        client = await self.connect()
        with self.assertLogs(level="DEBUG") as logs:
            alice = await self.add_user("alice")
            unknown = [("authorization", "Bearer s3cret-unknown")]
            for metadata in (alice.bearer, unknown):
                for call in (
                    client.auth_profiles.GetOwnProfile(
                        profiles_pb2.GetOwnProfileRequest(), metadata=metadata
                    ),
                    client.auth_step_up_pin.ChangeOwnPin(
                        pin_pb2.ChangeOwnPinRequest(old_pin="86421", new_pin="97531"),
                        metadata=metadata,
                    ),
                ):
                    try:
                        await call
                    except GrpcError:
                        pass  # refused, a line of the log too
        told = "\n".join(logs.output)
        self.assertIn("ChangeOwnPin", told)
        token = alice.bearer[0][1].removeprefix("Bearer ")
        for secret in (token, "s3cret-unknown", PASSWORD):
            self.assertNotIn(secret, told)
        for pin in ("86421", "97531"):
            # not a part of a longer number: grpcio logs the addresses of objects
            self.assertNotRegex(told, rf"(?<!\d){pin}(?!\d)")
