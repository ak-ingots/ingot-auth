"""The values of the attributes in MongoDB, shared by the storages keeping them."""

__all__ = ("build_bson_values", "build_bson_value", "build_value", "build_values")

import datetime
import decimal
import typing as t

from bson.decimal128 import Decimal128
from bson.int64 import Int64

from ingot_auth.attrs import ATTR_KINDS

if t.TYPE_CHECKING:
    from collections.abc import Mapping

    from ingot_auth.attrs import AuthAttrValue

    from .collection import Document

# the kinds by their names, as a document keeps them
KINDS: t.Final = {name: kind for kind, name in ATTR_KINDS.items()}


def build_bson_values(values: "Mapping[str, AuthAttrValue]") -> "list[Document]":
    """
    The values of the attributes of a context for a document: their names,
    their kinds and their values of BSON, a list, as a name has dots.
    """
    return [
        {
            "name": name,
            "kind": ATTR_KINDS[type(value)],
            "value": build_bson_value(value),
        }
        for name, value in values.items()
    ]


def build_values(documents: "list[Document]") -> "dict[str, AuthAttrValue]":
    """The values of the attributes from a document, of their kinds."""
    return {
        document["name"]: build_value(document["value"], KINDS[document["kind"]])
        for document in documents
    }


def build_bson_value(value: "AuthAttrValue") -> object:
    """A value of BSON: a decimal a ``Decimal128``, a date its midnight in UTC."""
    if isinstance(value, decimal.Decimal):
        return Decimal128(value)
    # a datetime is a date too: a date alone is not one of BSON
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return datetime.datetime(
            value.year, value.month, value.day, tzinfo=datetime.UTC
        )
    return value


def build_value(value: object, kind: type) -> "AuthAttrValue":
    """A value of a kind from that of BSON."""
    if isinstance(value, Decimal128):
        return value.to_decimal()
    if kind is datetime.date and isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, Int64):  # an int over 32 bits: no kind of an attribute
        return int(value)
    return t.cast("AuthAttrValue", value)
