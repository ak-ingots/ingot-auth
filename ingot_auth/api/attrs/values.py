"""The values of the attributes as messages."""

__all__ = ("build_attr_value", "build_attr_value_message", "build_attr_values")

import datetime
import decimal
import typing as t

from ingot_auth.attrs import AuthAttrValue

from .errors import AuthAttrValueInvalidError
from .v1 import attrs_pb2

if t.TYPE_CHECKING:
    from collections.abc import Iterable


def build_attr_values(
    messages: "Iterable[attrs_pb2.AttrValue]",
) -> dict[str, AuthAttrValue]:
    """
    Internal: the values a client gives, by the names of their attributes;
    whether each is of the kind of its attribute, the attribute checks.

    :raises AuthAttrValueInvalidError: a value is not given, a decimal is not
        one, or an attribute has two.
    """
    values: dict[str, AuthAttrValue] = {}
    for message in messages:
        if message.name in values:
            raise AuthAttrValueInvalidError.for_name(message.name)
        values[message.name] = build_attr_value(message)
    return values


def build_attr_value(message: attrs_pb2.AttrValue) -> AuthAttrValue:
    """
    Internal: the value of an attribute by its message.

    :raises AuthAttrValueInvalidError: no value is given, or a decimal is not
        one.
    """
    match message.WhichOneof("value"):
        case "bool_value":
            return message.bool_value
        case "int_value":
            return message.int_value
        case "decimal_value":
            try:
                value = decimal.Decimal(message.decimal_value)
            except decimal.InvalidOperation:
                raise AuthAttrValueInvalidError.for_name(message.name) from None
            if not value.is_finite():
                raise AuthAttrValueInvalidError.for_name(message.name)
            return value
        case "datetime_value":
            return message.datetime_value.ToDatetime(tzinfo=datetime.UTC)
        case "date_value":
            date = message.date_value
            try:
                return datetime.date(date.year, date.month, date.day)
            except ValueError:
                raise AuthAttrValueInvalidError.for_name(message.name) from None
        case "str_value":
            return message.str_value
    raise AuthAttrValueInvalidError.for_name(message.name)


def build_attr_value_message(name: str, value: AuthAttrValue) -> attrs_pb2.AttrValue:
    """Internal: the message of the value of an attribute."""
    message = attrs_pb2.AttrValue(name=name)
    # a bool before an int, a datetime before a date: one is the other
    if isinstance(value, bool):
        message.bool_value = value
    elif isinstance(value, int):
        message.int_value = value
    elif isinstance(value, decimal.Decimal):
        message.decimal_value = str(value)
    elif isinstance(value, datetime.datetime):
        message.datetime_value.FromDatetime(value)
    elif isinstance(value, datetime.date):
        message.date_value.year = value.year
        message.date_value.month = value.month
        message.date_value.day = value.day
    else:
        message.str_value = value
    return message
