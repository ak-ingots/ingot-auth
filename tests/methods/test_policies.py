"""The policies of the core: the length and the characters of a value."""

import unittest
from dataclasses import dataclass, field

from ingots.puer import Factory, Slot, Unit

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.policies import (
    AuthChars,
    AuthCharsConfig,
    AuthCharsPolicy,
    AuthLengthConfig,
    AuthLengthPolicy,
    AuthPolicyViolationError,
)

from tests import OperationsMixin


@dataclass(frozen=True, slots=True, kw_only=True)
class Value:
    value: str = field(repr=False)


class RangeLength(AuthLengthPolicy):
    CONFIG = AuthLengthConfig(min=2, max=3)


class NicknameChars(AuthCharsPolicy):
    CONFIG = AuthCharsConfig(allowed=AuthChars.LETTERS | AuthChars.DIGITS, extra="_")


class StrongChars(AuthCharsPolicy):
    CONFIG = AuthCharsConfig(required=AuthChars.DIGITS | AuthChars.SYMBOLS)


class WordsChars(AuthCharsPolicy):
    CONFIG = AuthCharsConfig(required=AuthChars.SPACES)


class PoliciesUnit(Unit):
    any_length = Factory(AuthLengthPolicy)
    range_length = Factory(RangeLength)
    any_chars = Factory(AuthCharsPolicy)
    nickname_chars = Factory(NicknameChars)
    strong_chars = Factory(StrongChars)
    words_chars = Factory(WordsChars)


class PoliciesProject(AuthMemoryProject):
    policies = Slot(PoliciesUnit)


class PoliciesTestCase(OperationsMixin, unittest.IsolatedAsyncioTestCase):
    async def test_a_value_keeps_a_policy_or_breaks_it(self) -> None:
        self.project = project = PoliciesProject()
        policies_unit = project.policies
        for policy, name, kept, broken in (
            (policies_unit.any_length, "length", ("", "a" * 1000), ()),
            (policies_unit.range_length, "length", ("ab", "abc"), ("a", "abcd")),
            (policies_unit.any_chars, "chars", ("", "a b\t-"), ()),
            (
                policies_unit.nickname_chars,
                "chars",
                ("alice_7", "алиса", "٣"),  # letters and digits of any script
                ("ali ce", "ali-ce", "ali\tce", "x²"),
            ),
            (
                policies_unit.strong_chars,
                "chars",
                ("horse7!", "horse7€", "horse7—"),
                ("horse7", "horse!", "horse²!"),
            ),
            (policies_unit.words_chars, "chars", ("a b",), ("a\nb",)),
        ):
            for value in kept:
                with self.subTest(policy.cls.__name__, kept=value):
                    await self.run_operation(policy, Value(value=value))
            for value in broken:
                with self.subTest(policy.cls.__name__, broken=value):
                    with self.assertRaises(AuthPolicyViolationError) as error:
                        await self.run_operation(policy, Value(value=value))
                    self.assertEqual(error.exception.policy, name)
                    self.assertEqual(
                        str(error.exception), f"the value breaks the policy '{name}'"
                    )
