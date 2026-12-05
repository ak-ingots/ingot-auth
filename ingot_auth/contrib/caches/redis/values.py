"""The values the parts of the cache in Redis keep, as those of JSON."""

__all__ = ("build_json_time", "build_json_values", "build_time", "build_values")

import datetime
import decimal
import typing as t

from ingot_auth.attrs import ATTR_KINDS

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrValue

# the kinds by their names, as JSON keeps them
KINDS: t.Final = {name: kind for kind, name in ATTR_KINDS.items()}


def build_json_time(time: datetime.datetime) -> str:
    return time.isoformat()


def build_time(data: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(data)


def build_json_values(values: "Mapping[str, AuthAttrValue]") -> list[list[object]]:
    """
    The values of the attributes of a context for JSON: the name of the
    attribute, the kind of the value and the value, a decimal, a time and a
    date as strings.
    """
    return [
        [name, ATTR_KINDS[type(value)], _build_json_value(value)]
        for name, value in values.items()
    ]


def build_values(data: list[list[t.Any]]) -> "dict[str, AuthAttrValue]":
    """The values of the attributes from JSON, of their kinds."""
    return {name: _build_value(KINDS[kind], value) for name, kind, value in data}


def _build_json_value(value: "AuthAttrValue") -> object:
    if isinstance(value, decimal.Decimal):
        return str(value)
    # a time and a date alike, a time being a date
    if isinstance(value, datetime.date):
        return value.isoformat()
    return value


def _build_value(kind: type, value: t.Any) -> "AuthAttrValue":
    if kind is decimal.Decimal:
        return decimal.Decimal(value)
    if kind is datetime.datetime:
        return build_time(value)
    if kind is datetime.date:
        return datetime.date.fromisoformat(value)
    return t.cast("AuthAttrValue", value)
