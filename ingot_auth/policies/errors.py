"""The errors of the policies."""

__all__ = ("AuthPolicyViolationError", "get_violated_policies")

import typing as t

from ingots.puer import UserError


class AuthPolicyViolationError(UserError):
    """
    A value breaks a policy. ``args`` are the message and the name of the
    policy, not the value, a password, say.
    """

    args: tuple[str, str]

    @classmethod
    def for_policy(cls, policy: str) -> t.Self:
        return cls(f"the value breaks the policy {policy!r}", policy)

    @property
    def policy(self) -> str:
        return self.args[1]

    @t.override
    def __str__(self) -> str:
        return str(self.args[0])


def get_violated_policies(
    violations: BaseExceptionGroup[AuthPolicyViolationError],
) -> tuple[str, ...]:
    """The names of the policies a group of them broke, in their order."""
    names: list[str] = []
    for violation in violations.exceptions:
        # a policy running a group of its own nests the violations of the group
        if isinstance(violation, BaseExceptionGroup):
            names.extend(get_violated_policies(violation))
        else:
            names.append(violation.policy)
    return tuple(names)
