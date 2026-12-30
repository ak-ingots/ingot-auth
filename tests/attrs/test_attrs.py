import datetime
import decimal
import typing as t
import unittest

from google.protobuf import timestamp_pb2
from google.type import date_pb2
from ingots.defaults import Project
from ingots.puer import Slot, Unit

from ingot_auth.api.attrs.errors import AuthAttrValueInvalidError
from ingot_auth.api.attrs.v1 import attrs_pb2
from ingot_auth.api.attrs.values import (
    build_attr_info_message,
    build_attr_purposes,
    build_attr_value,
    build_attr_value_message,
    build_attr_values,
)
from ingot_auth.attrs import (
    AuthAttrInfo,
    AuthAttrInvalidError,
    AuthAttrPurpose,
    AuthAttrValue,
    BaseAuthAttrUnit,
)

NOW: t.Final = datetime.datetime(2026, 12, 5, 12, 0, tzinfo=datetime.UTC)


class LevelAttrUnit(BaseAuthAttrUnit[int]):
    PURPOSE = AuthAttrPurpose.FUNCTIONAL

    @t.override
    def _check(self, value: int) -> bool:
        return value >= 0


class BaseShownAttrUnit[ValueType: (str, int)](BaseAuthAttrUnit[ValueType]):
    """A base of attributes, generic still: the attribute names the kind."""

    PURPOSE = AuthAttrPurpose.FUNCTIONAL


class NameAttrUnit(BaseShownAttrUnit[str]):
    pass


class BirthdayAttrUnit(BaseAuthAttrUnit[datetime.date]):
    PURPOSE = AuthAttrPurpose.NECESSARY


class GameUnit(Unit):
    level = Slot(LevelAttrUnit)
    display_name = Slot(NameAttrUnit)
    birthday = Slot(BirthdayAttrUnit)


class GameProject(Project):
    game = Slot(GameUnit)


class AttrsTestCase(unittest.TestCase):
    @t.override
    def setUp(self) -> None:
        self.project = GameProject()
        self.game = self.project.game

    def test_an_attribute_tells_its_place_kind_and_purpose(self) -> None:
        self.assertEqual(
            [
                attr_unit.describe()
                for attr_unit in (self.game.level, self.game.display_name)
            ],
            [
                AuthAttrInfo(
                    name="game.level", kind="int", purpose=AuthAttrPurpose.FUNCTIONAL
                ),
                AuthAttrInfo(
                    name="game.display_name",
                    kind="str",
                    purpose=AuthAttrPurpose.FUNCTIONAL,
                ),
            ],
        )

    def test_a_value_is_taken_of_its_exact_kind_and_checked(self) -> None:
        self.assertEqual(self.game.level.take(3), 3)
        self.assertEqual(self.game.display_name.take("Ann"), "Ann")
        birthday = datetime.date(1990, 2, 14)
        self.assertEqual(self.game.birthday.take(birthday), birthday)
        for attr_unit, value, reason in (
            (self.game.level, True, "kind"),
            (self.game.level, "3", "kind"),
            (self.game.birthday, NOW, "kind"),
            (self.game.level, -1, "check"),
        ):
            with self.subTest(value=value):
                with self.assertRaises(AuthAttrInvalidError) as error:
                    attr_unit.take(value)
                self.assertEqual(
                    (error.exception.attr, error.exception.reason),
                    (attr_unit.full_name, reason),
                )
                self.assertIn(attr_unit.full_name, str(error.exception))


class AttrValuesTestCase(unittest.TestCase):
    def test_every_kind_has_its_message(self) -> None:
        for value in (
            True,
            7,
            decimal.Decimal("1.50"),
            decimal.Decimal("-1." + "1" * 33),
            decimal.Decimal("1E+6144"),
            decimal.Decimal("1E-6176"),
            NOW,
            datetime.date(1990, 2, 14),
            "Ann",
        ):
            with self.subTest(value=value):
                message = build_attr_value_message("game.x", value)
                taken = build_attr_value(message)
                self.assertEqual((taken, type(taken)), (value, type(value)))

    def test_the_values_come_by_their_names(self) -> None:
        values: dict[str, AuthAttrValue] = {"a": 1, "b": "x"}
        messages = [build_attr_value_message(n, v) for n, v in values.items()]
        self.assertEqual(build_attr_values(messages), values)

    def test_every_purpose_has_its_message_one_not_known_passed_by(self) -> None:
        messages = [
            build_attr_info_message(
                AuthAttrInfo(name="a", kind="str", purpose=purpose)
            ).purpose
            for purpose in AuthAttrPurpose
        ]
        self.assertEqual(len(set(messages)), len(AuthAttrPurpose))
        for purpose, message in zip(AuthAttrPurpose, messages, strict=True):
            self.assertEqual(build_attr_purposes([message]), {purpose})
        unspecified = attrs_pb2.ATTR_PURPOSE_UNSPECIFIED
        self.assertEqual(build_attr_purposes([unspecified]), frozenset())

    def test_what_is_no_value_of_a_kind_is_refused(self) -> None:
        for messages in (
            [attrs_pb2.AttrValue(name="a")],
            [attrs_pb2.AttrValue(name="a", decimal_value="1,50")],
            [attrs_pb2.AttrValue(name="a", decimal_value="NaN")],
            [attrs_pb2.AttrValue(name="a", decimal_value="1." + "1" * 34)],
            [attrs_pb2.AttrValue(name="a", decimal_value="1E+6145")],
            [attrs_pb2.AttrValue(name="a", decimal_value="1E-6177")],
            [
                attrs_pb2.AttrValue(
                    name="a", datetime_value=timestamp_pb2.Timestamp(seconds=2**40)
                )
            ],
            [
                attrs_pb2.AttrValue(
                    name="a",
                    date_value=date_pb2.Date(year=2026, month=2, day=30),
                )
            ],
            [
                attrs_pb2.AttrValue(name="a", int_value=1),
                attrs_pb2.AttrValue(name="a", int_value=2),
            ],
        ):
            with self.subTest(messages=messages):
                with self.assertRaises(AuthAttrValueInvalidError) as error:
                    build_attr_values(messages)
                self.assertEqual(error.exception.name, "a")
                self.assertIn("a:", str(error.exception))
