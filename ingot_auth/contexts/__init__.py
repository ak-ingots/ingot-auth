"""
The contexts of the flows: what a request gives a place, a flow, each a
unit of attributes, :class:`BaseAuthContext`, in the slot ``context`` of the
flow, its attributes in its slots, autonomous units of
:mod:`ingot_auth.attrs`. It takes the values of a request, by the names of
the attributes, which they read, typed: ``context.device.get(values)``. The
attributes of the auth, :mod:`.attrs`; the context of its flows,
:class:`AuthFlowContext`.
"""

__all__ = (
    "AuthAttrSource",
    "AuthContextInvalidError",
    "AuthDeviceAttrUnit",
    "AuthFlowContext",
    "AuthIpAttrUnit",
    "AuthLocaleAttrUnit",
    "BaseAuthContext",
    "BaseAuthContextAttrUnit",
    "BaseAuthDerivedAttrUnit",
    "BaseAuthRequiredAttrUnit",
)

from ingots.puer import Slot

from .attrs import AuthDeviceAttrUnit, AuthIpAttrUnit, AuthLocaleAttrUnit
from .base import (
    AuthAttrSource,
    BaseAuthContext,
    BaseAuthContextAttrUnit,
    BaseAuthDerivedAttrUnit,
    BaseAuthRequiredAttrUnit,
)
from .errors import AuthContextInvalidError


class AuthFlowContext(BaseAuthContext):
    """
    What every flow of the auth takes of a request: the device and the
    locale of the client, the IP of the transport. The context of a flow
    extends it, an application or an addon adding its own attributes by a
    subclass of it in the slot ``context`` of the flow.
    """

    device = Slot(AuthDeviceAttrUnit)
    locale = Slot(AuthLocaleAttrUnit)
    ip = Slot(AuthIpAttrUnit)
