"""
The base of the attributes: an attribute is code, a unit of a module or a
package of its own, autonomous, bound by a slot where it is used, a context
of a flow, the profiles; its place, its full name, is its domain, the name
in the metadata, the key of its value. Its value is a scalar of a kind, the
parameter of its class: ``AuthDisplayNameAttrUnit(BaseAuthAttrUnit[str])``.
"""

__all__ = (
    "ATTR_KINDS",
    "AuthAttrInfo",
    "AuthAttrPurpose",
    "AuthAttrValue",
    "AuthAttrInvalidError",
    "BaseAuthAttrUnit",
)

import datetime
import decimal
import types
import typing as t

from ingots.puer import Unit

from .data import ATTR_KINDS, AuthAttrInfo, AuthAttrPurpose, AuthAttrValue
from .errors import AuthAttrInvalidError


class BaseAuthAttrUnit[
    ValueType: (bool, int, decimal.Decimal, datetime.datetime, datetime.date, str)
](Unit):
    """
    An attribute: a value of its kind, the parameter of its class, read once
    at the creation of the class; its purpose, :attr:`PURPOSE`; its check of
    a value, :meth:`_check`, of the value alone, a rule of the project being
    a policy of the place it is bound to.
    """

    PURPOSE: t.ClassVar[AuthAttrPurpose]

    _attr_kind: t.ClassVar[type]

    @t.override
    def __init_subclass__(cls, **kwargs: t.Any) -> None:
        super().__init_subclass__(**kwargs)
        # a base generic still, its parameter a type variable, sets none: the
        # attribute extending it does
        for base in types.get_original_bases(cls):
            for arg in t.get_args(base):
                if arg in ATTR_KINDS:
                    cls._attr_kind = arg

    @t.final
    def describe(self) -> AuthAttrInfo:
        """The attribute as a client sees it, the metadata."""
        return AuthAttrInfo(
            name=self.full_name,
            kind=ATTR_KINDS[self._attr_kind],
            purpose=self.PURPOSE,
        )

    @t.final
    def take(self, value: object) -> ValueType:
        """
        A value from outside, of no type, as one of the kind, checked.

        :raises AuthAttrInvalidError: of another kind, or refused by the check.
        """
        # the exact type: a bool is an int to isinstance, a datetime a date
        if type(value) is not self._attr_kind:
            raise AuthAttrInvalidError.for_kind(
                self.full_name, ATTR_KINDS[self._attr_kind]
            )
        taken = t.cast(ValueType, value)
        if not self._check(taken):
            raise AuthAttrInvalidError.for_check(self.full_name)
        return taken

    def _check(self, value: ValueType) -> bool:
        """Whether a value of the kind is one of the attribute: any here."""
        return True
