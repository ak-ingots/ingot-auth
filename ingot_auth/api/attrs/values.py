"""The values of the attributes as messages."""

__all__ = (
    "build_attr_info_message",
    "build_attr_purposes",
    "build_attr_value",
    "build_attr_value_message",
    "build_attr_values",
    "build_datetime",
)

import datetime
import decimal
import typing as t

from ingot_auth.attrs import AuthAttrInfo, AuthAttrPurpose, AuthAttrValue

from .errors import AuthAttrValueInvalidError
from .v1 import attrs_pb2

if t.TYPE_CHECKING:
    from collections.abc import Iterable

    from google.protobuf import timestamp_pb2

# decimal128 of IEEE 754: what a storage keeps to the last digit, MongoDB no more
DECIMALS: t.Final = decimal.Context(
    prec=34,
    Emin=-6143,
    Emax=6144,
    traps=[decimal.InvalidOperation, decimal.Inexact],
)

KINDS: t.Final = {
    "bool": attrs_pb2.ATTR_KIND_BOOL,
    "int": attrs_pb2.ATTR_KIND_INT,
    "decimal": attrs_pb2.ATTR_KIND_DECIMAL,
    "datetime": attrs_pb2.ATTR_KIND_DATETIME,
    "date": attrs_pb2.ATTR_KIND_DATE,
    "str": attrs_pb2.ATTR_KIND_STR,
}
PURPOSES: t.Final = {
    AuthAttrPurpose.NECESSARY: attrs_pb2.ATTR_PURPOSE_NECESSARY,
    AuthAttrPurpose.FUNCTIONAL: attrs_pb2.ATTR_PURPOSE_FUNCTIONAL,
    AuthAttrPurpose.ANALYTICS: attrs_pb2.ATTR_PURPOSE_ANALYTICS,
    AuthAttrPurpose.MARKETING: attrs_pb2.ATTR_PURPOSE_MARKETING,
}


def build_attr_values(
    messages: "Iterable[attrs_pb2.AttrValue]",
) -> dict[str, AuthAttrValue]:
    """
    Internal: the values a client gives, by the names of their attributes;
    whether each is of the kind of its attribute, the attribute checks.

    :raises AuthAttrValueInvalidError: an attribute has two values, or one
        :func:`build_attr_value` refuses.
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

    :raises AuthAttrValueInvalidError: no value is given, a decimal is not
        one or is over decimal128, or a date or a time is none.
    """
    match message.WhichOneof("value"):
        case "bool_value":
            return message.bool_value
        case "int_value":
            return message.int_value
        case "decimal_value":
            try:
                value = DECIMALS.create_decimal(message.decimal_value)
            except decimal.InvalidOperation, decimal.Inexact:
                raise AuthAttrValueInvalidError.for_name(message.name) from None
            if not value.is_finite():
                raise AuthAttrValueInvalidError.for_name(message.name)
            return value
        case "datetime_value":
            return build_datetime(message.name, message.datetime_value)
        case "date_value":
            date = message.date_value
            try:
                return datetime.date(date.year, date.month, date.day)
            except ValueError:
                raise AuthAttrValueInvalidError.for_name(message.name) from None
        case "str_value":
            return message.str_value
    raise AuthAttrValueInvalidError.for_name(message.name)


def build_datetime(name: str, message: "timestamp_pb2.Timestamp") -> datetime.datetime:
    """
    Internal: the time a client gives as ``name``.

    :raises AuthAttrValueInvalidError: it is out of range.
    """
    try:
        return message.ToDatetime(tzinfo=datetime.UTC)
    except ValueError:
        raise AuthAttrValueInvalidError.for_name(name) from None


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


def build_attr_info_message(info: AuthAttrInfo) -> attrs_pb2.AttrInfo:
    """Internal: the message of an attribute as the metadata gives it."""
    return attrs_pb2.AttrInfo(
        name=info.name, kind=KINDS[info.kind], purpose=PURPOSES[info.purpose]
    )


def build_attr_purposes(
    messages: "Iterable[attrs_pb2.AttrPurpose.ValueType]",
) -> frozenset[AuthAttrPurpose]:
    """Internal: the purposes a client gives, those it knows not passed by."""
    purposes = {message: purpose for purpose, message in PURPOSES.items()}
    return frozenset(purposes[m] for m in messages if m in purposes)
