"""The base of the servicers of the methods."""

__all__ = ("BaseAuthGrpcMethodServicer",)

import typing as t

from ingot_grpcio.grpc.services import GrpcServicer

from ..base import Context, GrpcAuthRpcContext

if t.TYPE_CHECKING:
    from ingot_auth.project import AuthProject


class BaseAuthGrpcMethodServicer(GrpcServicer):
    """
    A servicer of a method, its starts open to anyone, as every flow is: they
    run for the caller of the auth, ``auth.system``, whatever a call bears,
    given the flags of the flows by the group ``auth.grp_system``.
    :attr:`METHOD` is the name of the slot of the method it serves: an
    application binding the method under another name subclasses it.
    """

    # the name of the method served: the path of its slot in the methods
    METHOD: t.ClassVar[str]

    project: "AuthProject"

    @t.final
    def get_rpc_context(self, context: Context) -> GrpcAuthRpcContext:
        """The context of a call, as the RPCs of the methods see it."""
        return GrpcAuthRpcContext(context)
