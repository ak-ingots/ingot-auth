"""
The parameters of the policies: a policy takes a part of the parameters of
its group, told by a protocol, and a group the parameters made of the parts
its policies take.
"""

__all__ = ("AuthGivenParameters", "AuthGivenPolicies", "AuthHasValue")

import typing as t
from dataclasses import dataclass, field

from ingots.defaults.operations import BaseOperation
from ingots.puer import Factories


class AuthHasValue(t.Protocol):
    """Parameters with a value of a user, normalized but in a group of the given."""

    @property
    def value(self) -> str: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthGivenParameters:
    """A value as a client gave it, not normalized yet, not in its ``repr``."""

    value: str = field(repr=False)


AuthGivenPolicies: t.TypeAlias = Factories[BaseOperation[AuthGivenParameters, t.Any]]
"""
The group of the policies of a value as given, in every flow taking it, before
it is normalized: its length, as to normalize a huge one holds the server for
seconds. Nothing stricter, or who signed up before it signs in no more.
"""
