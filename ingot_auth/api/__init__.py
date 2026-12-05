"""
The auth as the messages of its contract, of no transport: the RPCs of its
services as mixins, each turning a request into the parameters of an
operation and its result into the reply, run for the caller a context of a
call tells; the servicers of gRPC and the endpoints of HTTP mix them in,
each adapting its own context, so that both transports answer alike. It
needs protobuf alone, no grpcio.
"""

__all__ = (
    "PROFILE_HASH_KEY",
    "AuthEmailCodeRpc",
    "AuthMetadataRpc",
    "AuthNicknameRpc",
    "AuthPasswordRpc",
    "AuthPinRpc",
    "AuthProfileAttrsRpc",
    "AuthProfilesRpc",
    "AuthRpc",
    "AuthSessionRpc",
    "AuthSessionsRpc",
    "AuthSignInRpc",
    "AuthSignOutRpc",
    "AuthSignUpRpc",
    "BaseAuthMethodRpc",
    "BaseAuthRpcContext",
    "parse_bearer_token",
)

from .base import (
    PROFILE_HASH_KEY,
    AuthRpc,
    AuthSessionRpc,
    parse_bearer_token,
)
from .context import BaseAuthRpcContext
from .metadata.rpcs import AuthMetadataRpc
from .methods.base import BaseAuthMethodRpc
from .methods.email_code.rpcs import AuthEmailCodeRpc
from .methods.nickname.rpcs import AuthNicknameRpc
from .methods.password.rpcs import AuthPasswordRpc
from .profiles.attrs.rpcs import AuthProfileAttrsRpc
from .profiles.rpcs import AuthProfilesRpc
from .sessions.rpcs import AuthSessionsRpc
from .sign_in.rpcs import AuthSignInRpc
from .sign_out.rpcs import AuthSignOutRpc
from .sign_up.rpcs import AuthSignUpRpc
from .step_up.pin.rpcs import AuthPinRpc
