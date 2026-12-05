"""The data of the attributes: the kinds of a value, the purposes, the info."""

__all__ = ("ATTR_KINDS", "AuthAttrInfo", "AuthAttrPurpose", "AuthAttrValue")

import datetime
import decimal
import enum
import typing as t
from dataclasses import dataclass

# a scalar a backend keeps natively, a field of a document of MongoDB, a
# column of SQL, so that it is queried as itself
type AuthAttrValue = (
    bool | int | decimal.Decimal | datetime.datetime | datetime.date | str
)

# the kinds of a value by their names, as the metadata tells them; a datetime
# before a date, a date being one to isinstance
ATTR_KINDS: t.Final[dict[type, str]] = {
    bool: "bool",
    int: "int",
    decimal.Decimal: "decimal",
    datetime.datetime: "datetime",
    datetime.date: "date",
    str: "str",
}


class AuthAttrPurpose(enum.StrEnum):
    """
    Why a value is collected, the categories of a consent of a client:
    ``necessary`` asks none, the sign-in, the safety; the others a consent
    of the user, a value of one not consented dropped.
    """

    NECESSARY = "necessary"
    FUNCTIONAL = "functional"
    ANALYTICS = "analytics"
    MARKETING = "marketing"


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthAttrInfo:
    """An attribute as a client sees it: its name, its kind, its purpose."""

    name: str
    kind: str
    purpose: AuthAttrPurpose
