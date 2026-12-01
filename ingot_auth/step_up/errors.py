"""
The answers of the step-up: none a failure of the server, each telling that
the operation did not run and what it needs; the session stays.
"""

__all__ = (
    "AuthProofLockedError",
    "AuthProofNotConfiguredError",
    "AuthProofRefusedError",
    "AuthProofRequiredError",
    "AuthSignInRequiredError",
)

import typing as t

from ingots.puer import UserError

from .data import AuthProof


class AuthProofRequiredError(UserError):
    """
    No proof, or none of a kind accepted: the client asks the user for one
    of ``accepted``, the kinds the guard of the operation accepts, which
    the user has set up, by the profile, and sends the same call again with
    it. ``args`` are the message, then the kinds.
    """

    args: tuple[str, tuple[type[AuthProof], ...]]

    @classmethod
    def for_kinds(cls, accepted: tuple[type[AuthProof], ...]) -> t.Self:
        names = ", ".join(kind.__name__ for kind in accepted)
        return cls(f"a proof is required: {names}", accepted)

    @property
    def accepted(self) -> tuple[type[AuthProof], ...]:
        return self.args[1]

    @t.override
    def __str__(self) -> str:
        return str(self.args[0])


class AuthProofNotConfiguredError(UserError):
    """
    A proof of a kind the caller has not set up: the client knows it no
    more than the profile tells, reads it again, and leads the user to set
    one up. ``args`` are the message, then the kind.
    """

    args: tuple[str, type[AuthProof]]

    @classmethod
    def for_kind(cls, kind: type[AuthProof]) -> t.Self:
        return cls(f"the proof is not set up: {kind.__name__}", kind)

    @property
    def kind(self) -> type[AuthProof]:
        return self.args[1]

    @t.override
    def __str__(self) -> str:
        return str(self.args[0])


class AuthProofRefusedError(UserError):
    """
    A wrong proof: the client asks again, the session stays. ``args`` are
    the message; it never tells the secret.
    """

    @classmethod
    def for_kind(cls, kind: type[AuthProof]) -> t.Self:
        return cls(f"the proof is refused: {kind.__name__}")


class AuthProofLockedError(UserError):
    """
    A proof of a kind locked after its failures, a PIN: refused, right or
    not, till the user sets it again or proves by another kind. ``args``
    are the message, then the kind.
    """

    args: tuple[str, type[AuthProof]]

    @classmethod
    def for_kind(cls, kind: type[AuthProof]) -> t.Self:
        return cls(f"the proof is locked: {kind.__name__}", kind)

    @property
    def kind(self) -> type[AuthProof]:
        return self.args[1]

    @t.override
    def __str__(self) -> str:
        return str(self.args[0])


class AuthSignInRequiredError(UserError):
    """
    The setup of a kind past the minutes after the sign-in, no proof given:
    the user signs in again, the session kept. ``args`` are the message.
    """

    @classmethod
    def create(cls) -> t.Self:
        return cls("a fresh sign-in is required")
