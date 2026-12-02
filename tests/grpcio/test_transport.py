"""
The parts of the transport over gRPC: the token, the peer, the policies of
the errors.
"""

import unittest
from unittest import mock

import grpc
from ingot_grpcio.grpc.errors import GrpcError

from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.contrib.transports.grpcio.base import (
    get_bearer_token,
    get_peer_ip,
)
from ingot_auth.contrib.transports.grpcio.attrs import (
    build_attr_values,
)
from ingot_auth.step_up.pin import AuthPinInvalidError, AuthPinProof
from ingot_auth.step_up import (
    AuthProofLockedError,
    AuthProofNotConfiguredError,
    AuthProofRefusedError,
    AuthProofRequiredError,
    AuthPasswordProof,
    AuthSignInRequiredError,
)
from ingot_auth.caches import AuthAttemptNotFoundError
from ingot_auth.contrib.transports.grpcio.challenges import build_challenge
from ingot_auth.methods import (
    AuthMethodDeniedError,
    AuthMethodInvalidError,
    AuthMethodNotFoundError,
    AuthMethodRefusedError,
    AuthMethodUnsupportedError,
)
from ingot_auth.registry import AuthItemInvalidError
from ingot_auth.sessions import (
    AuthSessionExpiredError,
    AuthSessionsLimitError,
)
from ingot_auth.storages import (
    AuthIdentityConflictError,
    AuthSessionCloseReason,
    AuthSessionNotFoundError,
)


from .fixtures import TstProject


class BearerTokenTestCase(unittest.TestCase):
    def test_the_token_is_that_of_the_bearer_scheme(self) -> None:
        for metadata, token in (
            (None, None),
            ((), None),
            ((("authorization", "Bearer abc"),), "abc"),
            ((("x-trace", "1"), ("authorization", "bearer abc")), "abc"),
            ((("authorization", "Basic abc"),), None),
            ((("authorization", "Bearer "),), None),
            ((("authorization", b"Bearer abc"),), None),
        ):
            with self.subTest(metadata=metadata):
                self.assertEqual(get_bearer_token(metadata), token)


class PeerIpTestCase(unittest.TestCase):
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


class ErrorPoliciesTestCase(unittest.TestCase):
    def test_the_errors_of_the_methods_have_their_statuses(self) -> None:
        project = TstProject()
        errors = project.grpc.errors
        for policy, error, code, reason, metadata in (
            (
                errors.auth_method_not_found,
                AuthMethodNotFoundError.for_name("nickname"),
                grpc.StatusCode.NOT_FOUND,
                "METHOD_NOT_FOUND",
                {"method": "nickname"},
            ),
            (
                errors.auth_method_refused,
                AuthMethodRefusedError.create(),
                grpc.StatusCode.UNAUTHENTICATED,
                "METHOD_REFUSED",
                {},
            ),
            (
                errors.auth_method_denied,
                AuthMethodDeniedError.for_name("nickname"),
                grpc.StatusCode.PERMISSION_DENIED,
                "METHOD_DENIED",
                {"method": "nickname"},
            ),
            (
                errors.auth_method_invalid,
                AuthMethodInvalidError.for_field("password", ("length", "chars")),
                grpc.StatusCode.INVALID_ARGUMENT,
                "METHOD_INVALID",
                {"field": "password", "policies": "length,chars"},
            ),
            (
                errors.auth_attempt_not_found,
                AuthAttemptNotFoundError.create(),
                grpc.StatusCode.NOT_FOUND,
                "ATTEMPT_NOT_FOUND",
                {},
            ),
            (
                errors.auth_method_unsupported,
                AuthMethodUnsupportedError.for_flow("sign_up"),
                grpc.StatusCode.FAILED_PRECONDITION,
                "METHOD_UNSUPPORTED",
                {"flow": "sign_up"},
            ),
            (
                errors.auth_identity_conflict,
                AuthIdentityConflictError.for_kind("nickname"),
                grpc.StatusCode.ALREADY_EXISTS,
                "IDENTITY_CONFLICT",
                {"kind": "nickname"},
            ),
            (
                errors.auth_session_not_found,
                AuthSessionNotFoundError.for_token(),
                grpc.StatusCode.UNAUTHENTICATED,
                "SESSION_NOT_FOUND",
                {},
            ),
            (
                errors.auth_session_expired,
                AuthSessionExpiredError.for_reason(
                    AuthSessionCloseReason.EXPIRED_ABSOLUTE
                ),
                grpc.StatusCode.UNAUTHENTICATED,
                "SESSION_EXPIRED",
                {"reason": "expired_absolute"},
            ),
            (
                errors.auth_sessions_limit,
                AuthSessionsLimitError.for_count(3),
                grpc.StatusCode.RESOURCE_EXHAUSTED,
                "SESSIONS_LIMIT",
                {"count": "3"},
            ),
            (
                errors.auth_proof_required,
                AuthProofRequiredError.for_kinds((AuthPasswordProof,)),
                grpc.StatusCode.PERMISSION_DENIED,
                "PROOF_REQUIRED",
                {"accepted": "password"},
            ),
            (
                errors.auth_proof_not_configured,
                AuthProofNotConfiguredError.for_kind(AuthPasswordProof),
                grpc.StatusCode.PERMISSION_DENIED,
                "PROOF_NOT_CONFIGURED",
                {"kind": "password"},
            ),
            (
                errors.auth_proof_refused,
                AuthProofRefusedError.for_kind(AuthPasswordProof),
                grpc.StatusCode.PERMISSION_DENIED,
                "PROOF_REFUSED",
                {},
            ),
            (
                errors.auth_proof_locked,
                AuthProofLockedError.for_kind(AuthPinProof),
                grpc.StatusCode.PERMISSION_DENIED,
                "PROOF_LOCKED",
                {"kind": "pin"},
            ),
            (
                errors.auth_sign_in_required,
                AuthSignInRequiredError.create(),
                grpc.StatusCode.PERMISSION_DENIED,
                "SIGN_IN_REQUIRED",
                {},
            ),
            (
                errors.auth_pin_invalid,
                AuthPinInvalidError.for_policies(("digits", "length")),
                grpc.StatusCode.INVALID_ARGUMENT,
                "PIN_INVALID",
                {"policies": "digits,length"},
            ),
        ):
            with self.subTest(reason=reason):
                failure = GrpcError.from_status(policy.encode(error))
                self.assertEqual(
                    (failure.code, failure.domain, failure.reason, failure.metadata),
                    (code, "ingot-auth", reason, metadata),
                )


class AttrValuesTestCase(unittest.TestCase):
    def test_what_is_no_value_of_an_attribute_is_refused(self) -> None:
        for attr_values in (
            [attrs_pb2.AttrValue(attr_uid=1)],
            [attrs_pb2.AttrValue(attr_uid=1, decimal_value="1,50")],
            [attrs_pb2.AttrValue(attr_uid=1, decimal_value="NaN")],
            [
                attrs_pb2.AttrValue(attr_uid=1, int_value=1),
                attrs_pb2.AttrValue(attr_uid=1, int_value=2),
            ],
        ):
            with self.subTest(attr_values=attr_values):
                with self.assertRaises(AuthItemInvalidError) as error:
                    build_attr_values(attr_values, "sessions.attrs")
                self.assertEqual(error.exception.key, 1)


class ChallengesTestCase(unittest.TestCase):
    def test_a_challenge_with_no_message_is_refused(self) -> None:
        with self.assertRaises(TypeError) as error:
            build_challenge("x", "a code")
        self.assertEqual(str(error.exception), "no message of a challenge str")
