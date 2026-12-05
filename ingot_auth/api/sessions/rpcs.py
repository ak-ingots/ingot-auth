"""The sessions as messages: the RPCs of their service, of no transport."""

__all__ = (
    "CLOSE_REASONS",
    "AuthSessionsRpc",
    "build_session_message",
    "build_session_record_message",
)

import typing as t

from ingot_auth.sessions import (
    AuthListClosedSessionsParameters,
    AuthListSessionsParameters,
    AuthOwnSession,
    AuthRevokeAllSessionsParameters,
    AuthRevokeOwnSessionParameters,
    AuthSessionInfo,
    AuthSweepSessionsParameters,
)
from ingot_auth.storages import AuthSessionCloseReason

from ..attrs.v1 import attrs_pb2
from ..attrs.values import build_attr_value_message
from ..base import AuthSessionRpc
from .v1 import sessions_pb2

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrValue

    from ..context import BaseAuthRpcContext

#: The reason a session closed as the contract names it, each of the domain.
CLOSE_REASONS: t.Final[
    dict[AuthSessionCloseReason, sessions_pb2.CloseReason.ValueType]
] = {
    AuthSessionCloseReason.SIGNED_OUT: sessions_pb2.CLOSE_REASON_SIGNED_OUT,
    AuthSessionCloseReason.REVOKED: sessions_pb2.CLOSE_REASON_REVOKED,
    AuthSessionCloseReason.EVICTED: sessions_pb2.CLOSE_REASON_EVICTED,
    AuthSessionCloseReason.EXPIRED_IDLE: sessions_pb2.CLOSE_REASON_EXPIRED_IDLE,
    AuthSessionCloseReason.EXPIRED_ABSOLUTE: sessions_pb2.CLOSE_REASON_EXPIRED_ABSOLUTE,
}


class AuthSessionsRpc(AuthSessionRpc):
    """
    The sessions of the caller of the token: its own, listed and revoked; those
    of a profile, the record of its sign-ins, revoked all, for an operator.
    """

    @t.final
    async def rpc_list_own_sessions(
        self,
        request: sessions_pb2.ListOwnSessionsRequest,
        context: "BaseAuthRpcContext",
    ) -> sessions_pb2.ListOwnSessionsResponse:
        factory = self.project.auth.sessions.op_list_own
        sessions = await self.rpc_run_operation(factory, None, context)
        return sessions_pb2.ListOwnSessionsResponse(
            sessions=[build_session_message(session) for session in sessions]
        )

    @t.final
    async def rpc_revoke_own_session(
        self,
        request: sessions_pb2.RevokeOwnSessionRequest,
        context: "BaseAuthRpcContext",
    ) -> sessions_pb2.RevokeOwnSessionResponse:
        parameters = AuthRevokeOwnSessionParameters(session_uid=request.session_uid)
        factory = self.project.auth.sessions.op_revoke_own
        await self.rpc_run_operation(factory, parameters, context)
        return sessions_pb2.RevokeOwnSessionResponse()

    @t.final
    async def rpc_revoke_other_sessions(
        self,
        request: sessions_pb2.RevokeOtherSessionsRequest,
        context: "BaseAuthRpcContext",
    ) -> sessions_pb2.RevokeOtherSessionsResponse:
        factory = self.project.auth.sessions.op_revoke_others
        count = await self.rpc_run_operation(factory, None, context)
        return sessions_pb2.RevokeOtherSessionsResponse(count=count)

    @t.final
    async def rpc_list_sessions(
        self, request: sessions_pb2.ListSessionsRequest, context: "BaseAuthRpcContext"
    ) -> sessions_pb2.ListSessionsResponse:
        parameters = AuthListSessionsParameters(profile_uid=request.profile_uid)
        factory = self.project.auth.sessions.op_list
        sessions = await self.rpc_run_operation(factory, parameters, context)
        return sessions_pb2.ListSessionsResponse(
            sessions=[build_session_record_message(session) for session in sessions]
        )

    @t.final
    async def rpc_list_closed_sessions(
        self,
        request: sessions_pb2.ListClosedSessionsRequest,
        context: "BaseAuthRpcContext",
    ) -> sessions_pb2.ListClosedSessionsResponse:
        has = request.HasField
        parameters = AuthListClosedSessionsParameters(
            slice_uid=request.slice_uid if has("slice_uid") else None,
            profile_uid=request.profile_uid if has("profile_uid") else None,
            limit=request.limit or 100,
        )
        factory = self.project.auth.sessions.op_list_closed
        sessions = await self.rpc_run_operation(factory, parameters, context)
        return sessions_pb2.ListClosedSessionsResponse(
            sessions=[build_session_record_message(session) for session in sessions]
        )

    @t.final
    async def rpc_revoke_sessions(
        self, request: sessions_pb2.RevokeSessionsRequest, context: "BaseAuthRpcContext"
    ) -> sessions_pb2.RevokeSessionsResponse:
        parameters = AuthRevokeAllSessionsParameters(profile_uid=request.profile_uid)
        factory = self.project.auth.sessions.op_revoke_all
        count = await self.rpc_run_operation(factory, parameters, context)
        return sessions_pb2.RevokeSessionsResponse(count=count)

    @t.final
    async def rpc_sweep_sessions(
        self, request: sessions_pb2.SweepSessionsRequest, context: "BaseAuthRpcContext"
    ) -> sessions_pb2.SweepSessionsResponse:
        factory = self.project.auth.sessions.op_sweep
        count = await self.rpc_run_operation(
            factory, AuthSweepSessionsParameters(), context
        )
        return sessions_pb2.SweepSessionsResponse(count=count)


def build_session_message(session: AuthOwnSession) -> sessions_pb2.Session:
    """Internal: the message of an open session of the caller's own."""
    message = sessions_pb2.Session(
        uid=session.uid,
        is_current=session.is_current,
        context=_build_context(session.context),
    )
    message.opened_at.FromDatetime(session.opened_at)
    message.seen_at.FromDatetime(session.seen_at)
    return message


def build_session_record_message(
    session: AuthSessionInfo,
) -> sessions_pb2.SessionRecord:
    """Internal: the message of a session of a profile, open or closed."""
    message = sessions_pb2.SessionRecord(
        uid=session.uid,
        profile_uid=session.profile_uid,
        method=session.method,
        context=_build_context(session.context),
    )
    message.opened_at.FromDatetime(session.opened_at)
    message.seen_at.FromDatetime(session.seen_at)
    if session.closed_at is not None:
        message.closed_at.FromDatetime(session.closed_at)
    if session.close_reason is not None:
        message.close_reason = CLOSE_REASONS[session.close_reason]
    return message


def _build_context(
    values: "Mapping[str, AuthAttrValue]",
) -> list[attrs_pb2.AttrValue]:
    return [build_attr_value_message(name, value) for name, value in values.items()]
