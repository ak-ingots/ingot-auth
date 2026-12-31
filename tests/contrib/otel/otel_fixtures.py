"""
The auth of the contrib of OpenTelemetry in memory, joined with the project of
the addon, and the spans and the points of the durations a test reads.

The names told to OpenTelemetry are written here as the contract they are,
never read from the code under test.
"""

import typing as t
from collections.abc import Iterable

from ingot_otel import OTelProject, OTelUnit
from ingot_otel.logging import OTelLoggingUnit
from ingot_otel.settings import OTelConfigs, OTelSettingsUnit
from ingots.puer import Slot
from opentelemetry.sdk.metrics.export import (
    HistogramDataPoint,
    InMemoryMetricReader,
    MetricReader,
)
from opentelemetry.sdk.trace import ReadableSpan, SpanProcessor
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from ingot_auth.__main__ import (
    AuthMemoryProject,
    AuthMemorySignInUnit,
    AuthMemoryUnit,
)
from ingot_auth.contrib.otel import (
    AuthOTelEmailCodeMethod,
    AuthOTelSignInUnit,
    AuthOTelSignUpUnit,
)
from ingot_auth.logging import AuthLoggingUnit
from ingot_auth.methods.email_code import AuthEmailCodeConfigs
from ingot_auth.methods.nickname import AuthNicknameConfigs, AuthNicknameMethod
from ingot_auth.settings import AuthConfigs, AuthSettingsUnit
from ingot_auth.testing.methods import AuthTestingMethod

from tests.methods.test_password import TstMethodsUnit as TstPasswordMethodsUnit

DURATION = "ingots.operation.duration"
NAME = "ingots.operation.name"
CLASS = "ingots.operation.class"
OUTCOME = "ingots.operation.outcome"
METHOD = "method"

EMAIL: t.Final = "secret.reader@mail.example"
NICKNAME: t.Final = "secret_nick"
PASSWORD: t.Final = "correct horse battery staple"


class ObservedOTelUnit(OTelUnit):
    """Its ``reader`` and ``exporter`` are what a test reads."""

    def __init__(self) -> None:
        super().__init__()
        self.reader = InMemoryMetricReader()
        self.exporter = InMemorySpanExporter()

    @t.override
    def _iter_metric_readers(self) -> Iterable[MetricReader]:
        yield self.reader

    @t.override
    def _iter_span_processors(self) -> Iterable[SpanProcessor]:
        yield SimpleSpanProcessor(self.exporter)


class TstSignInUnit(AuthOTelSignInUnit, AuthMemorySignInUnit):
    """Joined with the one of the auth in memory, as an application joins its own."""


class TstMethodsUnit(TstPasswordMethodsUnit):
    nickname = Slot(AuthNicknameMethod)
    email_code = Slot(AuthOTelEmailCodeMethod)
    # a method of the application: out of the catalogue of the contrib
    testing = Slot(AuthTestingMethod)


class TstAuthUnit(AuthMemoryUnit):
    methods = Slot(TstMethodsUnit)
    sign_in = Slot(TstSignInUnit)
    sign_up = Slot(AuthOTelSignUpUnit)


class TstConfigs(OTelConfigs, AuthEmailCodeConfigs, AuthNicknameConfigs, AuthConfigs):
    pass


class TstSettingsUnit(OTelSettingsUnit, AuthSettingsUnit):
    configs = Slot(TstConfigs)


class TstLoggingUnit(OTelLoggingUnit, AuthLoggingUnit):
    project: "TstProject"


class TstProject(OTelProject, AuthMemoryProject):
    settings = Slot(TstSettingsUnit)
    logging = Slot(TstLoggingUnit)
    otel = Slot(ObservedOTelUnit)
    auth = Slot(TstAuthUnit)


def get_spans(project: TstProject, cls: str) -> list[ReadableSpan]:
    """The spans of the operations of the class ``cls``, the first ended first."""
    return [
        span
        for span in project.otel.exporter.get_finished_spans()
        if (span.attributes or {}).get(CLASS) == cls
    ]


def get_points(project: TstProject, cls: str | None = None) -> list[HistogramDataPoint]:
    """The points of the histogram of the durations, of the class ``cls`` if given."""
    data = project.otel.reader.get_metrics_data()
    points: list[HistogramDataPoint] = []
    for resource_metrics in data.resource_metrics if data else ():
        for scope_metrics in resource_metrics.scope_metrics:
            for metric in scope_metrics.metrics:
                if metric.name == DURATION:
                    points.extend(
                        point
                        for point in t.cast(t.Any, metric.data).data_points
                        if cls is None or (point.attributes or {}).get(CLASS) == cls
                    )
    return points


def get_all_values(project: TstProject) -> list[object]:
    """Every value of every attribute of every span and point, and the statuses."""
    values: list[object] = []
    for span in project.otel.exporter.get_finished_spans():
        values.extend((span.attributes or {}).values())
        values.append(span.status.description)
        values.append(span.name)
    for point in get_points(project):
        values.extend((point.attributes or {}).values())
    return values
