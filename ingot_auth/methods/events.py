"""The events of the steps of the flows."""

__all__ = ("AuthFlowStep", "AuthStepped")

import enum
import typing as t
from dataclasses import dataclass

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs.data import AuthAttrValue


class AuthFlowStep(enum.StrEnum):
    """A step of a flow: its start by a method, an answer to its challenge."""

    START = "start"
    ANSWER = "answer"


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthStepped:
    """
    A step of a flow done, or refused: the flow, the method, the step, the
    attempt it keeps for an answer, the profile once the flow is done, the
    reason of a refusal, the class of its error, and the values of the
    context of the request, by their names, which a listener reads by the
    attributes of the context of the flow, typed, or by their purposes, the
    analytics, a funnel of the steps keyed by the attempt.
    """

    flow: str
    method: str
    step: AuthFlowStep
    context: "Mapping[str, AuthAttrValue]"
    attempt_uid: str | None = None
    profile_uid: str | None = None
    refused: str | None = None
