"""
The method of a nickname and a password, of one step: an application declares
it as a slot of its methods, ``nickname = Slot(AuthNicknameMethod)``. The
nickname is checked in every flow by the group ``policies_nickname``, its
length, before it is normalized; that of a sign-up by the group of the
policies of the method, its slot ``policies_sign_up_nickname``, empty unless
an application gives policies to it in a subclass, the password by that of
the password of the profile, ``policies_set`` of
:class:`~ingot_auth.methods.password.AuthPassword`. The
password is kept as its hash, the secret of the profile. Its flows are
toggled by its configs, :class:`AuthNicknameConfigs`, which the project mixes
into its own, and are its permissions, :class:`AuthNicknameMethod.Flags`.
"""

__all__ = (
    "AuthNicknameConfigs",
    "AuthNicknameMethod",
    "AuthNicknameLengthPolicy",
    "AuthNicknameSignUpParameters",
    "AuthNicknameSignUpPolicies",
    "AuthNicknameStart",
)

import typing as t
import unicodedata
from dataclasses import dataclass, field

from ingots.defaults.operations import (
    OperationMetadata,
    PermissionFlags,
    Permissions,
    PermissionsSlot,
)

from ingot_auth.methods import (
    AuthMethodRefusedError,
    AuthStep,
    AuthVerified,
    BaseAuthMethod,
)
from ingot_auth.methods.password import AuthPasswordSetParameters
from ingot_auth.policies import AuthGivenParameters, AuthGivenPolicies
from ingot_auth.storages import AuthIdentityNotFoundError

from .configs import AuthNicknameConfigs
from .policies import (
    AuthNicknameLengthPolicy,
    AuthNicknameSignUpParameters,
    AuthNicknameSignUpPolicies,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthNicknameStart:
    """What a sign-up and a sign-in start with: a nickname and its password."""

    nickname: str
    password: str = field(repr=False)


class AuthNicknameMethod(BaseAuthMethod[AuthNicknameStart, None, None]):
    """
    A nickname and a password. The nickname is normalized first, to NFKC and
    case-folded, so that ``Alice`` is ``alice``: the identifier of the kind
    ``nickname`` is the nickname normalized; the password is normalized by the
    password of the profile. A sign-up checks both by their policies and gives
    the hash of the password as the secret; a sign-in finds the profile by the
    nickname and verifies the password against its secret, a nickname bound
    to none against a hash of nothing all the same.
    """

    class Flags(PermissionFlags):
        """
        The flows of the method: a caller signs up and in by a nickname with
        their flags, which the toggles of the method give while a flow is open.
        """

        CAN_SIGN_UP = 1 << 0
        CAN_SIGN_IN = 1 << 1

    IDENTIFIER_KIND: t.ClassVar[str] = "nickname"

    permissions = PermissionsSlot(Flags)

    policies_nickname = AuthGivenPolicies(AuthNicknameLengthPolicy)
    policies_sign_up_nickname = AuthNicknameSignUpPolicies()

    @t.override
    def _get_sign_up_enabled(self) -> bool:
        return self._get_configs().AUTH_SIGN_UP_NICKNAME_ENABLED

    @t.override
    def _get_sign_in_enabled(self) -> bool:
        return self._get_configs().AUTH_SIGN_IN_NICKNAME_ENABLED

    @t.override
    def _get_sign_up_permissions(self) -> Permissions:
        return self.permissions(self.permissions.flags.CAN_SIGN_UP)

    @t.override
    def _get_sign_in_permissions(self) -> Permissions:
        return self.permissions(self.permissions.flags.CAN_SIGN_IN)

    @t.override
    async def _start_sign_up(
        self, parameters: AuthNicknameStart, metadata: OperationMetadata
    ) -> AuthStep:
        password_unit = self.project.auth.methods.password
        nickname = await self._take_nickname(parameters.nickname, metadata)
        value = await password_unit.normalize(parameters.password, metadata)
        await self._check(
            "nickname",
            self.policies_sign_up_nickname,
            AuthNicknameSignUpParameters(value=nickname),
            metadata,
        )
        await self._check(
            "password",
            password_unit.policies_set,
            AuthPasswordSetParameters(value=value, identifiers=(nickname,)),
            metadata,
        )
        return AuthVerified(subject=nickname, secret=await password_unit.hash(value))

    @t.override
    async def _start_sign_in(
        self, parameters: AuthNicknameStart, metadata: OperationMetadata
    ) -> AuthStep:
        password_unit = self.project.auth.methods.password
        nickname = await self._take_nickname(parameters.nickname, metadata)
        value = await password_unit.normalize(parameters.password, metadata)
        identities = self.project.auth.storage.profiles.identities
        uid: str | None
        try:
            uid = await identities.find_uid(self.IDENTIFIER_KIND, nickname)
        except AuthIdentityNotFoundError:
            uid = None
        secret = await password_unit.match(value, uid)
        if secret is None:
            raise AuthMethodRefusedError.create()
        return AuthVerified(subject=nickname, verified_by=secret)

    @t.final
    async def _take_nickname(self, nickname: str, metadata: OperationMetadata) -> str:
        """
        The nickname normalized, checked as given first, in every flow.

        :raises AuthMethodInvalidError: it breaks ``policies_nickname``.
        """
        await self._check(
            "nickname",
            self.policies_nickname,
            AuthGivenParameters(value=nickname),
            metadata,
        )
        return self._normalize_nickname(nickname)

    def _normalize_nickname(self, nickname: str) -> str:
        return unicodedata.normalize("NFKC", nickname).casefold()

    @t.final
    def _get_configs(self) -> AuthNicknameConfigs:
        # mixed into the configs of the project, as the doc of the package says
        return t.cast(AuthNicknameConfigs, self.project.settings.configs)
