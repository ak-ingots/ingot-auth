"""The projects, the servers and the clients of the tests over gRPC."""

import datetime
import socket
import typing as t
import unittest

from grpc import aio
from ingot_grpcio import GrpcProject
from ingot_grpcio.cli import GrpcCliUnit
from ingot_grpcio.grpc import GrpcUnit
from ingot_grpcio.grpc.clients import DefaultGrpcClient, GrpcClientsUnit
from ingot_grpcio.grpc.servers import DefaultGrpcServer, GrpcServersUnit
from ingot_grpcio.grpc.services import GrpcService
from ingot_grpcio.logging import GrpcLoggingUnit
from ingot_grpcio.settings import GrpcSettingsUnit
from ingot_grpcio.settings.configs import GrpcConfigs
from ingots.defaults.operations import Caller, Permissions
from ingots.defaults.settings.configs import BoolConfig
from ingots.puer import Slot
from ingots.testing import ProjectFixture

from ingot_auth.cli import AuthCliUnit
from ingot_auth import AuthProject
from ingot_auth.__main__ import (
    AuthMonthlyMemoryStorage,
    AuthMemoryMailUnit,
    AuthMemorySessionsUnit,
    AuthMemorySignInUnit,
)
from ingot_auth.access.groups import (
    AuthAnonymousGroup,
    AuthGroup,
    AuthGroupsOwner,
    AuthGroupsUnit,
)
from ingot_auth.access.members import (
    AuthMembersUnit,
)
from ingot_auth.auth import AuthUnit
from ingot_auth.contrib.caches.memory import AuthMemoryCache
from ingot_auth.contrib.transports.grpcio import (
    AuthGrpcPinBinding,
    AuthGrpcAdminBinding,
    AuthGrpcAttrsServicer,
    AuthGrpcEmailCodeBinding,
    AuthGrpcErrorsUnit,
    AuthGrpcFlowsBinding,
    AuthGrpcGroupsServicer,
    AuthGrpcMembersServicer,
    AuthGrpcMetadataBinding,
    AuthGrpcNicknameBinding,
    AuthGrpcNicknameServicer,
    AuthGrpcPasswordBinding,
    AuthGrpcSessionAttrsServicer,
    AuthGrpcSessionPresetsServicer,
    AuthGrpcSessionsBinding,
    AuthGrpcSignOutBinding,
    AuthGrpcTagsServicer,
)
from ingot_auth.api.access.groups.v1 import (
    groups_pb2_grpc,
)
from ingot_auth.api.access.members.v1 import (
    members_pb2_grpc,
)
from ingot_auth.contrib.transports.grpcio.base import (
    Context,
)
from ingot_auth.api.methods.nickname.v1 import nickname_pb2_grpc
from ingot_auth.api.profiles.attrs.v1 import (
    attrs_pb2_grpc as profile_attrs_pb2_grpc,
)
from ingot_auth.api.profiles.tags.v1 import (
    tags_pb2_grpc as profile_tags_pb2_grpc,
)
from ingot_auth.api.sessions.attrs.v1 import (
    attrs_pb2_grpc as session_attrs_pb2_grpc,
)
from ingot_auth.api.sessions.presets.v1 import (
    presets_pb2_grpc,
)
from ingot_auth.step_up.pin import AuthPinUnit
from ingot_auth.step_up import (
    AuthEveryCallGuard,
    AuthStepUpUnit,
)
from ingot_auth.contrib.dispatchers.memory import AuthMemoryDispatcher
from ingot_auth.methods.email_code import (
    AuthEmailCodeConfigs,
    AuthEmailCodeMethod,
)
from ingot_auth.logging import AuthLoggingUnit
from ingot_auth.metadata import (
    AuthMetadataUnit,
)
from ingot_auth.methods import (
    AuthMethodsUnit,
    BaseAuthMethod,
)
from ingot_auth.methods.nickname import (
    AuthNicknameConfigs,
    AuthNicknameMethod,
)
from ingot_auth.methods.password import AuthPassword, AuthScryptPasswordHasher
from ingot_auth.profiles.attrs import (
    AuthAttrsUnit,
)
from ingot_auth.profiles.tags import (
    AuthTagsUnit,
)
from ingot_auth.sessions.attrs import (
    AuthSessionAttrsUnit,
)
from ingot_auth.sessions.presets import (
    AuthSessionPresetsUnit,
)
from ingot_auth.settings import AuthSettingsUnit
from ingot_auth.settings import AuthConfigs
from ingot_auth.storages import (
    AuthAttrValue,
)

from tests import ROOT, masks

NOW: t.Final = datetime.datetime(2026, 11, 9, tzinfo=datetime.UTC)
HOUR: t.Final = datetime.timedelta(hours=1)
NOVEMBER: t.Final = "202611010000"  # the slice of NOW, by the month
ADMIN: t.Final = Caller(
    uid="admin",
    permissions=masks(
        *AuthTagsUnit.Flags,
        *AuthAttrsUnit.Flags,
        *AuthSessionAttrsUnit.Flags,
        *AuthSessionPresetsUnit.Flags,
        *AuthGroupsUnit.Flags,
        *AuthMembersUnit.Flags,
    ),
)


class AdminCaller:
    async def _get_caller(self, context: aio.ServicerContext[t.Any, t.Any]) -> Caller:
        return ADMIN


class TagsServicer(AdminCaller, AuthGrpcTagsServicer):
    pass


class AttrsServicer(AdminCaller, AuthGrpcAttrsServicer):
    pass


class SessionAttrsServicer(AdminCaller, AuthGrpcSessionAttrsServicer):
    pass


class SessionPresetsServicer(AdminCaller, AuthGrpcSessionPresetsServicer):
    pass


class GroupsServicer(AdminCaller, AuthGrpcGroupsServicer):
    pass


class MembersServicer(AdminCaller, AuthGrpcMembersServicer):
    pass


class TstAdminBinding:
    auth_profiles_tags = GrpcService(profile_tags_pb2_grpc.TagsStub, TagsServicer)
    auth_profiles_attrs = GrpcService(profile_attrs_pb2_grpc.AttrsStub, AttrsServicer)
    auth_sessions_attrs = GrpcService(
        session_attrs_pb2_grpc.AttrsStub, SessionAttrsServicer
    )
    auth_sessions_presets = GrpcService(
        presets_pb2_grpc.PresetsStub, SessionPresetsServicer
    )
    auth_access_groups = GrpcService(groups_pb2_grpc.GroupsStub, GroupsServicer)
    auth_access_members = GrpcService(members_pb2_grpc.MembersStub, MembersServicer)


class TstAnonymousServer(
    AuthGrpcMetadataBinding, AuthGrpcAdminBinding, DefaultGrpcServer
):
    pass


class TstServer(AuthGrpcMetadataBinding, TstAdminBinding, DefaultGrpcServer):
    pass


class TstClient(
    AuthGrpcPinBinding,
    AuthGrpcMetadataBinding,
    AuthGrpcAdminBinding,
    AuthGrpcNicknameBinding,
    AuthGrpcPasswordBinding,
    AuthGrpcEmailCodeBinding,
    AuthGrpcFlowsBinding,
    AuthGrpcSessionsBinding,
    DefaultGrpcClient,
):
    pass


class TstConfigs(AuthConfigs, GrpcConfigs):
    pass


class TstSettingsUnit(AuthSettingsUnit, GrpcSettingsUnit):
    configs = Slot(TstConfigs)


class TstLoggingUnit(AuthLoggingUnit, GrpcLoggingUnit):
    project: "TstProject"


class AdminsGroup(AuthGroup):
    @t.override
    def _get_permissions(self) -> Permissions:
        return super()._get_permissions() | masks(*AuthMembersUnit.Flags)


class ArchivistsGroup(AuthGroup):
    """Who deletes the old slices: no group of the core grants it."""

    @t.override
    def _get_permissions(self) -> Permissions:
        return super()._get_permissions() | masks(
            {"auth.activities.slices": 2, "auth.sessions.slices": 2}
        )


class TstAppUnit(AuthGroupsOwner):
    grp_admins = Slot(AdminsGroup)
    grp_archivists = Slot(ArchivistsGroup)


class TstAuthUnit(AuthUnit):
    storage = Slot(AuthMonthlyMemoryStorage)
    cache = Slot(AuthMemoryCache)


class TstClientsUnit(GrpcClientsUnit):
    default = Slot(TstClient)


class TstServersUnit(GrpcServersUnit):
    default = Slot(TstServer)


class TstAnonymousServersUnit(GrpcServersUnit):
    default = Slot(TstAnonymousServer)


class TstGrpcUnit(GrpcUnit):
    errors = Slot(AuthGrpcErrorsUnit)
    clients = Slot(TstClientsUnit)


class TstAdminGrpcUnit(TstGrpcUnit):
    servers = Slot(TstServersUnit)


class TstAnonymousGrpcUnit(TstGrpcUnit):
    servers = Slot(TstAnonymousServersUnit)


class TstCliUnit(AuthCliUnit, GrpcCliUnit):
    pass


class TstProject(AuthProject, GrpcProject):
    cli = Slot(TstCliUnit)
    settings = Slot(TstSettingsUnit)
    logging = Slot(TstLoggingUnit)
    auth = Slot(TstAuthUnit)
    grpc = Slot(TstGrpcUnit)
    app = Slot(TstAppUnit)


class TstAdminProject(TstProject):
    grpc = Slot(TstAdminGrpcUnit)


class TstAnonymousProject(TstProject):
    grpc = Slot(TstAnonymousGrpcUnit)


class ClosedAnonymousGroup(AuthAnonymousGroup):
    """The metadata closed to anyone."""

    @t.override
    def _get_permissions(self) -> Permissions:
        readers = masks(AuthMetadataUnit.Flags.CAN_READ)
        return super()._get_permissions() - readers


class ClosedAuthUnit(TstAuthUnit):
    grp_anonymous = Slot(ClosedAnonymousGroup)


class TstClosedProject(TstAnonymousProject):
    auth = Slot(ClosedAuthUnit)


class NoFlowMethod(BaseAuthMethod[str, str, None]):
    pass


class TstMethodsUnit(AuthMethodsUnit):
    nickname = Slot(AuthNicknameMethod)
    no_flow = Slot(NoFlowMethod)


class TstMethodsAuthUnit(TstAuthUnit):
    methods = Slot(TstMethodsUnit)


class TstMethodsConfigs(AuthNicknameConfigs, TstConfigs):
    AUTH_SIGN_UP_NICKNAME_ENABLED = BoolConfig(False)


class TstMethodsSettingsUnit(TstSettingsUnit):
    configs = Slot(TstMethodsConfigs)


class TstMethodsProject(TstAnonymousProject):
    settings = Slot(TstMethodsSettingsUnit)
    auth = Slot(TstMethodsAuthUnit)


class CheapHasher(AuthScryptPasswordHasher):
    SCRYPT_LOG_N = 4


class CheapPassword(AuthPassword):
    hasher_default = Slot(CheapHasher)


class TstNicknameMethodsUnit(AuthMethodsUnit):
    nickname = Slot(AuthNicknameMethod)
    password = Slot(CheapPassword)


class TstNicknameAuthUnit(TstAuthUnit):
    cache = Slot(AuthMemoryCache)
    sessions = Slot(AuthMemorySessionsUnit)
    sign_in = Slot(AuthMemorySignInUnit)
    methods = Slot(TstNicknameMethodsUnit)


class TstNicknameConfigs(AuthNicknameConfigs, TstConfigs):
    pass


class TstNicknameSettingsUnit(TstSettingsUnit):
    configs = Slot(TstNicknameConfigs)


class TstNicknameServer(
    AuthGrpcMetadataBinding,
    AuthGrpcAdminBinding,
    AuthGrpcNicknameBinding,
    AuthGrpcPasswordBinding,
    AuthGrpcSessionsBinding,
    AuthGrpcSignOutBinding,
    DefaultGrpcServer,
):
    pass


class TstNicknameServersUnit(GrpcServersUnit):
    default = Slot(TstNicknameServer)


class TstNicknameGrpcUnit(TstGrpcUnit):
    servers = Slot(TstNicknameServersUnit)


class TstNicknameProject(TstProject):
    settings = Slot(TstNicknameSettingsUnit)
    auth = Slot(TstNicknameAuthUnit)
    grpc = Slot(TstNicknameGrpcUnit)


class TagAdminsGroup(AuthGroup):
    @t.override
    def _get_permissions(self) -> Permissions:
        return super()._get_permissions() | masks(*AuthTagsUnit.Flags)


class TstStepUpAppUnit(TstAppUnit):
    grp_tag_admins = Slot(TagAdminsGroup)


class EveryCallStepUpUnit(AuthStepUpUnit):
    default = Slot(AuthEveryCallGuard)


class TstStepUpAuthUnit(TstNicknameAuthUnit):
    step_up = Slot(EveryCallStepUpUnit)


class TstStepUpProject(TstNicknameProject):
    """Its deletions proved by the password every call."""

    auth = Slot(TstStepUpAuthUnit)
    app = Slot(TstStepUpAppUnit)


class PinAdminsGroup(AuthGroup):
    @t.override
    def _get_permissions(self) -> Permissions:
        return super()._get_permissions() | masks(*AuthPinUnit.Flags)


class TstPinAppUnit(TstStepUpAppUnit):
    grp_pin_admins = Slot(PinAdminsGroup)


class TstPinUnit(AuthPinUnit):
    hasher = Slot(CheapHasher)


class PinStepUpUnit(EveryCallStepUpUnit):
    pin = Slot(TstPinUnit)


class TstPinAuthUnit(TstStepUpAuthUnit):
    step_up = Slot(PinStepUpUnit)


class TstPinServer(AuthGrpcPinBinding, TstNicknameServer):
    pass


class TstPinServersUnit(TstNicknameServersUnit):
    default = Slot(TstPinServer)


class TstPinGrpcUnit(TstNicknameGrpcUnit):
    servers = Slot(TstPinServersUnit)


class TstPinProject(TstStepUpProject):
    """Its deletions proved every call, by the password or a PIN."""

    auth = Slot(TstPinAuthUnit)
    app = Slot(TstPinAppUnit)
    grpc = Slot(TstPinGrpcUnit)


class TstEmailCodeMethodsUnit(AuthMethodsUnit):
    email_code = Slot(AuthEmailCodeMethod)


class TstEmailCodeAuthUnit(TstAuthUnit):
    cache = Slot(AuthMemoryCache)
    dispatcher = Slot(AuthMemoryDispatcher)
    sessions = Slot(AuthMemorySessionsUnit)
    sign_in = Slot(AuthMemorySignInUnit)
    methods = Slot(TstEmailCodeMethodsUnit)


class TstEmailCodeConfigs(AuthEmailCodeConfigs, TstConfigs):
    pass


class TstEmailCodeSettingsUnit(TstSettingsUnit):
    configs = Slot(TstEmailCodeConfigs)


class TstEmailCodeServer(
    AuthGrpcMetadataBinding,
    AuthGrpcEmailCodeBinding,
    AuthGrpcFlowsBinding,
    DefaultGrpcServer,
):
    pass


class TstEmailCodeServersUnit(GrpcServersUnit):
    default = Slot(TstEmailCodeServer)


class TstEmailCodeGrpcUnit(TstGrpcUnit):
    servers = Slot(TstEmailCodeServersUnit)


class TstEmailCodeProject(TstProject):
    mail = Slot(AuthMemoryMailUnit)
    settings = Slot(TstEmailCodeSettingsUnit)
    auth = Slot(TstEmailCodeAuthUnit)
    grpc = Slot(TstEmailCodeGrpcUnit)


def get_forwarded_ip(context: Context) -> str | None:
    """The IP the proxy of a test sets."""
    for key, value in context.invocation_metadata() or ():
        if key == "x-forwarded-for" and isinstance(value, str):
            return value
    return None


class ForwardedNicknameServicer(AuthGrpcNicknameServicer):
    """Behind a proxy: the IP is of the header it sets."""

    @t.override
    def _get_transport_attr_values(
        self, context: Context
    ) -> dict[str, AuthAttrValue | None]:
        return super()._get_transport_attr_values(context) | {
            "ip": get_forwarded_ip(context)
        }


class ForwardedNicknameBinding(AuthGrpcNicknameBinding):
    auth_methods_nickname = GrpcService(
        nickname_pb2_grpc.NicknameStub, ForwardedNicknameServicer
    )


class TstForwardedServer(ForwardedNicknameBinding, TstNicknameServer):
    pass


class TstForwardedServersUnit(TstNicknameServersUnit):
    default = Slot(TstForwardedServer)


class TstForwardedGrpcUnit(TstNicknameGrpcUnit):
    servers = Slot(TstForwardedServersUnit)


class TstForwardedProject(TstNicknameProject):
    grpc = Slot(TstForwardedGrpcUnit)


def find_free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class GrpcTestCase(unittest.IsolatedAsyncioTestCase):
    async def connect(
        self, project_cls: type[TstProject] = TstAdminProject, **configs: str
    ) -> TstClient:
        """The project of the test, of the class it chooses, its server and client."""
        fixture = ProjectFixture(
            project_cls,
            configs={
                "GRPC_DEFAULT_LISTEN_HOST": "127.0.0.1",
                "GRPC_DEFAULT_HOST": "127.0.0.1",
                "GRPC_DEFAULT_PORT": str(find_free_port()),
                **configs,
            },
        )
        self.project = await fixture.create(self)
        await self.project.grpc.servers.default
        return await self.project.grpc.clients.default

    async def run_as_root(self, factory: t.Any, parameters: t.Any) -> t.Any:
        operations = self.project.operations
        metadata = operations.create_metadata(ROOT)
        return await operations.runner.run(factory, parameters, metadata)
