"""The base of the contexts and of their attributes."""

__all__ = (
    "AuthAttrSource",
    "BaseAuthContext",
    "BaseAuthContextAttrUnit",
    "BaseAuthDerivedAttrUnit",
    "BaseAuthRequiredAttrUnit",
)

import abc
import datetime
import decimal
import enum
import typing as t

from ingots.puer import Slot, Unit

from ingot_auth.attrs import (
    AuthAttrInfo,
    AuthAttrInvalidError,
    AuthAttrPurpose,
    AuthAttrValue,
    BaseAuthAttrUnit,
)

from .errors import AuthContextInvalidError

if t.TYPE_CHECKING:
    from collections.abc import Mapping


class AuthAttrSource(enum.StrEnum):
    """Who gives the value of an attribute of a context."""

    CLIENT = "client"
    TRANSPORT = "transport"
    DERIVED = "derived"  # by the attribute, from the others of its context


class BaseAuthContextAttrUnit[
    ValueType: (bool, int, decimal.Decimal, datetime.datetime, datetime.date, str)
](BaseAuthAttrUnit[ValueType]):
    """
    An attribute of a context, of its source, :attr:`SOURCE`, the client's by
    default: :meth:`get` reads its value, typed, from the values of a
    request its context took, ``None`` if not given; one that must be given
    extends :class:`BaseAuthRequiredAttrUnit`.
    """

    SOURCE: t.ClassVar[AuthAttrSource] = AuthAttrSource.CLIENT

    def get(self, values: "Mapping[str, AuthAttrValue]") -> ValueType | None:
        """Its value among the values its context took."""
        return t.cast(ValueType | None, values.get(self.name))


class BaseAuthRequiredAttrUnit[
    ValueType: (bool, int, decimal.Decimal, datetime.datetime, datetime.date, str)
](BaseAuthContextAttrUnit[ValueType]):
    """An attribute a request must give: necessary, no consent dropping it."""

    PURPOSE = AuthAttrPurpose.NECESSARY

    @t.override
    def get(self, values: "Mapping[str, AuthAttrValue]") -> ValueType:
        # its context refuses the values of a request not giving it
        return t.cast(ValueType, values[self.name])


class BaseAuthDerivedAttrUnit[
    ValueType: (bool, int, decimal.Decimal, datetime.datetime, datetime.date, str)
](BaseAuthContextAttrUnit[ValueType]):
    """
    An attribute computed from the others of its context once they are
    taken, by :meth:`_derive`: its context, its parent, narrowed by its
    annotation, so that mypy checks what it reads.
    """

    SOURCE = AuthAttrSource.DERIVED

    @abc.abstractmethod
    def _derive(self, values: "Mapping[str, AuthAttrValue]") -> ValueType | None:
        raise NotImplementedError(f"{type(self).__qualname__}._derive")


class BaseAuthContext(Unit):
    """
    The context of a place, a flow: what a request gives it, its attributes
    in its slots, each its domain the place and its name,
    ``auth.sign_up.context.device``. It describes them, the metadata, and
    takes the values of a request, :meth:`take`, by their names, which its
    attributes read, typed.
    """

    @t.final
    def get_attrs(self) -> tuple[BaseAuthContextAttrUnit[t.Any], ...]:
        """The attributes in its slots, in the order of their declaration."""
        return tuple(
            getattr(self, name)
            for name, slot in type(self).slots_iter()
            if isinstance(slot, Slot) and issubclass(slot.cls, BaseAuthContextAttrUnit)
        )

    @t.final
    def describe(self) -> tuple[AuthAttrInfo, ...]:
        """The attributes the client gives, the metadata."""
        return tuple(
            attr_unit.describe()
            for attr_unit in self.get_attrs()
            if attr_unit.SOURCE is AuthAttrSource.CLIENT
        )

    @t.final
    def take(
        self,
        client: "Mapping[str, AuthAttrValue]",
        consent: frozenset[AuthAttrPurpose],
        transport: "Mapping[str, AuthAttrValue]",
    ) -> dict[str, AuthAttrValue]:
        """
        The values of a request, by the names of the attributes, by their
        sources: a name unknown passed by, as a newer client sends to an
        older server; those of a purpose not consented dropped, the necessary
        never; the derived computed after.

        :raises AuthContextInvalidError: one missing or invalid, every one
            named.
        """
        given = {AuthAttrSource.CLIENT: client, AuthAttrSource.TRANSPORT: transport}
        consented = [
            attr_unit
            for attr_unit in self.get_attrs()
            if attr_unit.PURPOSE is AuthAttrPurpose.NECESSARY
            or attr_unit.PURPOSE in consent
        ]
        values: dict[str, AuthAttrValue] = {}
        refused: list[str] = []
        for attr_unit in consented:
            if isinstance(attr_unit, BaseAuthDerivedAttrUnit):
                continue
            value = given[attr_unit.SOURCE].get(attr_unit.name)
            if value is None:
                if isinstance(attr_unit, BaseAuthRequiredAttrUnit):
                    refused.append(f"{attr_unit.name}: missing")
                continue
            try:
                values[attr_unit.name] = attr_unit.take(value)
            except AuthAttrInvalidError as error:
                refused.append(f"{attr_unit.name}: {error.reason}")
        if refused:
            raise AuthContextInvalidError.for_refused(self.full_name, tuple(refused))
        for attr_unit in consented:
            if isinstance(attr_unit, BaseAuthDerivedAttrUnit):
                if (derived := attr_unit._derive(values)) is not None:
                    values[attr_unit.name] = derived
        return values

    @t.final
    def select(
        self, values: "Mapping[str, AuthAttrValue]", *purposes: AuthAttrPurpose
    ) -> dict[str, AuthAttrValue]:
        """The values of attributes of the purposes, by their names."""
        return {
            attr_unit.name: values[attr_unit.name]
            for attr_unit in self.get_attrs()
            if attr_unit.name in values and attr_unit.PURPOSE in purposes
        }
