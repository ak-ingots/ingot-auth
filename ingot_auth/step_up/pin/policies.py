"""
The policies of a new PIN: the parameters of their group, its type, and the
policies of the core, digits alone and its length.
"""

__all__ = (
    "AuthPinDigitsPolicy",
    "AuthPinLengthPolicy",
    "AuthPinSetParameters",
    "AuthPinSetPolicies",
)

import typing as t
from dataclasses import dataclass, field

from ingots.defaults.operations import BaseOperation, OperationMetadata, Permissions
from ingots.puer import Factories

from ingot_auth.policies import (
    AuthLengthConfig,
    AuthLengthPolicy,
    AuthPolicyViolationError,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthPinSetParameters:
    """A new PIN given, its value: not in its ``repr``."""

    value: str = field(repr=False)


AuthPinSetPolicies: t.TypeAlias = Factories[BaseOperation[AuthPinSetParameters, t.Any]]
"""
The group of the policies of a new PIN: the slot of the PIN declares it,
``AuthPinSetPolicies(AuthPinDigitsPolicy, AppPinLength)``.
"""


class AuthPinDigitsPolicy(BaseOperation[AuthPinSetParameters, None]):
    """
    Digits alone, of ASCII: what a keypad of a phone types, whatever the
    locale, no other digits of Unicode.
    """

    # a check of a value the flow running it has given, nothing to require
    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()

    @t.override
    async def _run(
        self, parameters: AuthPinSetParameters, metadata: OperationMetadata
    ) -> None:
        value = parameters.value
        if not (value.isascii() and value.isdigit()):
            raise AuthPolicyViolationError.for_policy("digits")


class AuthPinLengthPolicy(AuthLengthPolicy):
    """
    4 to 8 digits: the 4 of a card of a bank at least, which the lock of its
    failures holds, 8 at most, still typed at once.
    """

    CONFIG = AuthLengthConfig(min=4, max=8)
