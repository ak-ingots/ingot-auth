"""The project of the tests over gRPC, its server, its client and its users."""

import socket
import typing as t
import unittest
from collections.abc import Iterator

import grpc
from grpc import aio
from ingot_grpcio import GrpcProject
from ingot_grpcio.cli import GrpcCliUnit
from ingot_grpcio.grpc import GrpcUnit
from ingot_grpcio.grpc.clients import DefaultGrpcClient, GrpcClientsUnit
from ingot_grpcio.grpc.errors import GrpcError
from ingot_grpcio.grpc.servers import DefaultGrpcServer, GrpcServersUnit
from ingot_grpcio.logging import GrpcLoggingUnit
from ingot_grpcio.settings import GrpcSettingsUnit
from ingot_grpcio.settings.configs import GrpcConfigs
from ingots.defaults.operations import Permissions
from ingots.puer import Slot
from ingots.testing import ProjectFixture

from ingot_auth import AuthProject
from ingot_auth.__main__ import AuthMemoryMailUnit, AuthMemoryUnit
from ingot_auth.access.groups import AuthGroup, AuthGroupsOwner
from ingot_auth.access.members import AuthMembersUnit
from ingot_auth.api.methods.nickname.v1 import nickname_pb2
from ingot_auth.cli import AuthCliUnit
from ingot_auth.contrib.transports.grpcio import (
    AuthGrpcAdminBinding,
    AuthGrpcEmailCodeBinding,
    AuthGrpcErrorsUnit,
    AuthGrpcFlowsBinding,
    AuthGrpcMetadataBinding,
    AuthGrpcNicknameBinding,
    AuthGrpcPasswordBinding,
    AuthGrpcPinBinding,
)
from ingot_auth.logging import AuthLoggingUnit
from ingot_auth.methods import AuthMethodsUnit
from ingot_auth.methods.email_code import AuthEmailCodeConfigs, AuthEmailCodeMethod
from ingot_auth.methods.nickname import AuthNicknameConfigs, AuthNicknameMethod
from ingot_auth.methods.password import AuthPassword, AuthScryptPasswordHasher
from ingot_auth.profiles import AuthProfilesUnit
from ingot_auth.profiles.attrs import AuthDisplayNameAttrUnit
from ingot_auth.settings import AuthConfigs, AuthSettingsUnit
from ingot_auth.step_up import AuthEveryCallGuard, AuthStepUpUnit
from ingot_auth.step_up.pin import AuthPinUnit
from ingot_auth.storages import AuthMembership

from tests import masks

PASSWORD: t.Final = "correct horse battery staple"
Bearer: t.TypeAlias = list[tuple[str, str]]


class TstServices(
    AuthGrpcMetadataBinding,
    AuthGrpcNicknameBinding,
    AuthGrpcEmailCodeBinding,
    AuthGrpcFlowsBinding,
    AuthGrpcPasswordBinding,
    AuthGrpcPinBinding,
    AuthGrpcAdminBinding,
):
    """Every service of the auth, for the server and its client."""


class TstServer(TstServices, DefaultGrpcServer):
    pass


class Deadline(aio.UnaryUnaryClientInterceptor):
    """No call of a test waits forever."""

    @t.override
    async def intercept_unary_unary(
        self, continuation: t.Any, client_call_details: t.Any, request: t.Any
    ) -> t.Any:
        return await continuation(client_call_details._replace(timeout=10), request)


class TstClient(TstServices, DefaultGrpcClient):
    @t.override
    def _iter_interceptors(self) -> Iterator[aio.ClientInterceptor]:
        yield from super()._iter_interceptors()
        yield Deadline()


class TstConfigs(AuthNicknameConfigs, AuthEmailCodeConfigs, AuthConfigs, GrpcConfigs):
    pass


class TstSettingsUnit(AuthSettingsUnit, GrpcSettingsUnit):
    configs = Slot(TstConfigs)


class TstLoggingUnit(AuthLoggingUnit, GrpcLoggingUnit):
    project: "TstProject"


class AdminsGroup(AuthGroup):
    """What no group of the core grants."""

    @t.override
    def _get_permissions(self) -> Permissions:
        return super()._get_permissions() | masks(
            *AuthMembersUnit.Flags,
            AuthPinUnit.Flags.CAN_RESET,
            {"auth.access.groups": 1, "auth.profiles.display_name": 4},
            {"auth.activities.slices": 2, "auth.sessions.slices": 2},
        )


class TstAppUnit(AuthGroupsOwner):
    grp_admins = Slot(AdminsGroup)


class CheapHasher(AuthScryptPasswordHasher):
    SCRYPT_LOG_N = 4


class CheapPassword(AuthPassword):
    hasher_default = Slot(CheapHasher)


class CheapPin(AuthPinUnit):
    hasher = Slot(CheapHasher)


class EightDigits(AuthEmailCodeMethod):
    CODE_LENGTH = 8


class TstMethodsUnit(AuthMethodsUnit):
    nickname = Slot(AuthNicknameMethod)
    email_code = Slot(EightDigits)
    password = Slot(CheapPassword)


class TstProfilesUnit(AuthProfilesUnit):
    display_name = Slot(AuthDisplayNameAttrUnit)


class TstStepUpUnit(AuthStepUpUnit):
    """A PIN set only with a proof, every call."""

    setup = Slot(AuthEveryCallGuard)
    pin = Slot(CheapPin)


class TstAuthUnit(AuthMemoryUnit):
    methods = Slot(TstMethodsUnit)
    profiles = Slot(TstProfilesUnit)
    step_up = Slot(TstStepUpUnit)


class TstServersUnit(GrpcServersUnit):
    default = Slot(TstServer)


class TstClientsUnit(GrpcClientsUnit):
    default = Slot(TstClient)


class TstGrpcUnit(GrpcUnit):
    errors = Slot(AuthGrpcErrorsUnit)
    servers = Slot(TstServersUnit)
    clients = Slot(TstClientsUnit)


class TstCliUnit(AuthCliUnit, GrpcCliUnit):
    pass


class TstProject(AuthProject, GrpcProject):
    cli = Slot(TstCliUnit)
    settings = Slot(TstSettingsUnit)
    logging = Slot(TstLoggingUnit)
    mail = Slot(AuthMemoryMailUnit)
    auth = Slot(TstAuthUnit)
    grpc = Slot(TstGrpcUnit)
    app = Slot(TstAppUnit)


class User(t.NamedTuple):
    uid: str
    bearer: Bearer


class GrpcTestCase(unittest.IsolatedAsyncioTestCase):
    async def connect(
        self, project_cls: type[TstProject] = TstProject, **configs: str
    ) -> TstClient:
        """The project of the test, its server, and a client of it."""
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = str(probe.getsockname()[1])
        fixture = ProjectFixture(
            project_cls,
            configs={
                "GRPC_DEFAULT_LISTEN_HOST": "127.0.0.1",
                "GRPC_DEFAULT_HOST": "127.0.0.1",
                "GRPC_DEFAULT_PORT": port,
                **configs,
            },
        )
        self.project = await fixture.create(self)
        await self.project.grpc.servers.default
        self.client = await self.project.grpc.clients.default
        return self.client

    async def sign_up(self, nickname: str, *groups: str) -> str:
        """The uid of a new user, a member of the groups."""
        request = nickname_pb2.SignUpRequest(nickname=nickname, password=PASSWORD)
        reply = await self.client.auth_methods_nickname.SignUp(request)
        uid = reply.result.signed_up.uid
        for group in groups:
            await self.project.auth.storage.access.members.add(
                AuthMembership(group=group, profile_uid=uid)
            )
        return uid

    async def sign_in(self, nickname: str, password: str = PASSWORD) -> Bearer:
        """The metadata of the calls of a new session of a user."""
        request = nickname_pb2.SignInRequest(nickname=nickname, password=password)
        reply = await self.client.auth_methods_nickname.SignIn(request)
        return [("authorization", f"Bearer {reply.result.signed_in.token}")]

    async def add_user(self, nickname: str, *groups: str) -> User:
        uid = await self.sign_up(nickname, *groups)
        return User(uid, await self.sign_in(nickname))

    async def assert_refused(
        self,
        call: t.Awaitable[object],
        code: grpc.StatusCode,
        reason: str,
        metadata: dict[str, str] | None = None,
    ) -> GrpcError:
        with self.assertRaises(GrpcError) as caught:
            await call
        error = caught.exception
        self.assertEqual(
            (error.code, error.reason, error.metadata), (code, reason, metadata or {})
        )
        return error
