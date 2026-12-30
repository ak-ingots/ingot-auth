"""The password of a profile: its hashers, its verifying, its hash made anew."""

import typing as t
import unittest
from unittest import mock

from ingots.puer import Slot

from ingot_auth.__main__ import AuthMemoryProject, AuthMemoryUnit
from ingot_auth.methods import AuthMethodsUnit
from ingot_auth.methods.password import (
    AuthPassword,
    AuthPbkdf2PasswordHasher,
    AuthScryptPasswordHasher,
    BaseAuthPasswordHasher,
)


# cheap for the tests
class TstScryptHasher(AuthScryptPasswordHasher):
    SCRYPT_LOG_N = 4


class TstCostlierScryptHasher(AuthScryptPasswordHasher):
    SCRYPT_LOG_N = 5


class TstPbkdf2Hasher(AuthPbkdf2PasswordHasher):
    ITERATIONS = 10


class TstCostlierPbkdf2Hasher(AuthPbkdf2PasswordHasher):
    ITERATIONS = 11


class TstPassword(AuthPassword):
    hasher_default = Slot(TstScryptHasher)
    hasher_pbkdf2 = Slot(TstPbkdf2Hasher)
    # makers of hashes of another cost, verifying none here
    hasher_costlier_scrypt = Slot(TstCostlierScryptHasher)
    hasher_costlier_pbkdf2 = Slot(TstCostlierPbkdf2Hasher)


class TstMethodsUnit(AuthMethodsUnit):
    password = Slot(TstPassword)


class TstAuthUnit(AuthMemoryUnit):
    methods = Slot(TstMethodsUnit)


class TstProject(AuthMemoryProject):
    auth = Slot(TstAuthUnit)


class PasswordTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.project = TstProject()
        self.password = self.project.auth.methods.password
        self.secrets = self.project.auth.storage.profiles.secrets

    async def test_a_password_verifies_against_the_secret_of_its_profile(
        self,
    ) -> None:
        await self.secrets.put("a1", await self.password.hash("correct horse"))
        await self.secrets.put("b2", await self.password.hash("another horse"))
        self.assertTrue(await self.password.verify("correct horse", "a1"))
        self.assertFalse(await self.password.verify("correct horsE", "a1"))
        self.assertFalse(await self.password.verify("correct horse", "b2"))

    async def test_no_profile_and_no_secret_verify_against_a_dummy(self) -> None:
        with mock.patch.object(
            TstPassword, "_verify", autospec=True, return_value=True
        ) as verify:
            self.assertFalse(await self.password.verify("x", None))
            self.assertFalse(await self.password.verify("x", "a1"))
        # one hash, made once: a new one each time would double the time
        self.assertEqual(verify.call_count, 2)
        self.assertEqual(len({call.args[2] for call in verify.call_args_list}), 1)

    async def test_a_right_password_is_hashed_again_by_the_default(self) -> None:
        for hasher in (
            self.password.hasher_costlier_scrypt,
            self.password.hasher_pbkdf2,
            self.password.hasher_costlier_pbkdf2,
        ):
            with self.subTest(type(hasher).__name__):
                before = hasher.hash("correct horse")
                await self.secrets.put("a1", before)
                self.assertFalse(await self.password.verify("correct horsE", "a1"))
                self.assertEqual(await self.secrets.get("a1"), before)
                self.assertTrue(await self.password.verify("correct horse", "a1"))
                after = await self.secrets.get("a1")
                self.assertTrue(after.startswith("$scrypt$ln=4,r=8,p=1$"), after)
                self.assertTrue(await self.password.verify("correct horse", "a1"))
                self.assertEqual(await self.secrets.get("a1"), after)

    async def test_a_password_hashed_again_undoes_no_change_made_meanwhile(
        self,
    ) -> None:
        old = "correct horse"
        before = self.password.hasher_costlier_scrypt.hash(old)
        for now, is_verified in ((old, True), ("another horse", False)):
            # hashed again by another sign-in, then changed by the user
            with self.subTest(now):
                meanwhile = await self.password.hash(now)
                await self.secrets.put("a1", before)

                async def hash_late(password: str) -> str:
                    await self.secrets.put("a1", meanwhile)
                    return "of the old one"

                with mock.patch.object(TstPassword, "hash", side_effect=hash_late):
                    self.assertIs(await self.password.verify(old, "a1"), is_verified)
                self.assertEqual(await self.secrets.get("a1"), meanwhile)

    async def test_a_hash_of_no_algorithm_known_verifies_nothing(self) -> None:
        for secret in ("", "x", "$argon2id$v=19$m=65536,t=3,p=4$c2FsdA$aGFzaA"):
            with self.subTest(secret=secret):
                await self.secrets.put("a1", secret)
                self.assertFalse(await self.password.verify("x", "a1"))


class HasherTestCase(unittest.TestCase):
    @t.override
    def setUp(self) -> None:
        self.project = TstProject()
        password_unit = self.project.auth.methods.password
        self.scrypt, self.pbkdf2 = (
            password_unit.hasher_default,
            password_unit.hasher_pbkdf2,
        )
        self.password = password_unit

    def test_a_hash_verifies_its_password_whatever_its_cost(self) -> None:
        for hasher, costlier in (
            (self.scrypt, self.password.hasher_costlier_scrypt),
            (self.pbkdf2, self.password.hasher_costlier_pbkdf2),
        ):
            for maker, is_old in ((hasher, False), (costlier, True)):
                with self.subTest(type(maker).__name__):
                    secret = maker.hash("correct horse")
                    self.assertTrue(hasher.verify("correct horse", secret))
                    self.assertFalse(hasher.verify("correct horsE", secret))
                    self.assertIs(hasher.needs_rehash(secret), is_old)
                    self.assertNotEqual(maker.hash("correct horse"), secret)  # its salt

    def test_what_is_no_hash_of_a_hasher_verifies_nothing(self) -> None:
        hashers: tuple[tuple[BaseAuthPasswordHasher, tuple[str, ...]], ...] = (
            (self.scrypt, ("ln=4,r=8", "ln=four,r=8,p=1")),
            (self.pbkdf2, ("n=10", "i")),
        )
        for hasher, wrong_parameters in hashers:
            _, name, right, salt, digest = hasher.hash("x").split("$")
            other = self.pbkdf2 if hasher is self.scrypt else self.scrypt
            for secret in (
                "",
                f"x${name}${right}${salt}${digest}",
                f"${other.NAME}${right}${salt}${digest}",
                f"${name}${right}$!!${digest}",
                f"${name}${right}${salt}$",
                *(f"${name}${wrong}${salt}${digest}" for wrong in wrong_parameters),
            ):
                with self.subTest(secret=secret):
                    self.assertFalse(hasher.verify("x", secret))
            self.assertTrue(hasher.needs_rehash(other.hash("x")))

    def test_the_cost_is_that_of_owasp_by_default(self) -> None:
        project = AuthMemoryProject()
        password_unit = project.auth.methods.password
        for hasher, prefix in (
            (password_unit.hasher_scrypt, "$scrypt$ln=17,r=8,p=1$"),
            (password_unit.hasher_pbkdf2, "$pbkdf2-sha256$i=600000$"),
        ):
            self.assertFalse(hasher.needs_rehash(f"{prefix}salt$hash"))

    def test_the_password_takes_no_hasher_by_default(self) -> None:
        self.assertIs(AuthPassword.hasher_default.cls, BaseAuthPasswordHasher)
