"""
The contracts of the storage of the profiles themselves, their identities and
the secrets of these and their PINs.
"""

__all__ = (
    "AuthIdentitiesStorageContract",
    "AuthPinsStorageContract",
    "AuthProfilesStorageContract",
    "AuthSecretsStorageContract",
)

import asyncio
import datetime
import decimal
import typing as t

from ingot_auth.attrs import AuthAttrValue
from ingot_auth.storages import (
    AuthIdentity,
    AuthIdentityConflictError,
    AuthIdentityNotFoundError,
    AuthPin,
    AuthPinNotFoundError,
    AuthProfile,
    AuthProfileConflictError,
    AuthProfileNotFoundError,
    AuthProfileSecrets,
    AuthSecretChangedError,
    AuthSecretNotFoundError,
)

from .base import BaseAuthContract

# a time as a storage keeps it: in UTC, to the millisecond
NOW: t.Final = datetime.datetime(2026, 11, 2, 9, 30, 15, 123000, datetime.UTC)
# the values of a context, one of each kind, as a request gives them
CONTEXT: "t.Final[dict[str, AuthAttrValue]]" = {
    "flag": True,
    "level": 2**40,
    "balance": decimal.Decimal("1.50"),
    "seen_at": NOW,
    "birthday": datetime.date(1990, 2, 14),
    "device": "iPhone",
}


class AuthProfilesStorageContract(BaseAuthContract):
    """The profiles of a storage, the values of their attributes, their secrets."""

    async def test_the_secrets_of_a_profile_are_given_at_once(self) -> None:
        profiles_unit = self.project.auth.storage.profiles
        self.assertEqual(await profiles_unit.get_secrets("a1"), AuthProfileSecrets())
        await profiles_unit.pins.put("a1", "pin-hash")
        await profiles_unit.pins.add_failure("a1")
        pin = AuthPin(secret="pin-hash", failures=1)
        self.assertEqual(
            await profiles_unit.get_secrets("a1"), AuthProfileSecrets(pin=pin)
        )
        await profiles_unit.secrets.put("a1", "hash")
        self.assertEqual(
            await profiles_unit.get_secrets("a1"),
            AuthProfileSecrets(password="hash", pin=pin),
        )
        await profiles_unit.pins.delete("a1")
        self.assertEqual(
            await profiles_unit.get_secrets("a1"), AuthProfileSecrets(password="hash")
        )

    async def test_a_profile_is_given_as_created(self) -> None:
        profile = AuthProfile(uid="a1", created_at=NOW)
        await self.project.auth.storage.profiles.create(profile)
        self.assertEqual(await self.project.auth.storage.profiles.get("a1"), profile)

    async def test_a_uid_is_taken_once(self) -> None:
        profiles_unit = self.project.auth.storage.profiles
        await profiles_unit.create(AuthProfile(uid="a1", created_at=NOW))
        with self.assertRaises(AuthProfileConflictError) as error:
            await profiles_unit.create(AuthProfile(uid="a1", created_at=NOW))
        self.assertEqual(error.exception.uid, "a1")

    async def test_an_unknown_uid_is_not_found(self) -> None:
        with self.assertRaises(AuthProfileNotFoundError) as error:
            await self.project.auth.storage.profiles.get("a1")
        self.assertEqual(error.exception.uid, "a1")

    async def test_the_values_of_the_attributes_come_of_their_kinds(self) -> None:
        profiles_unit = self.project.auth.storage.profiles
        await profiles_unit.create(AuthProfile(uid="a1", created_at=NOW))
        values: dict[str, AuthAttrValue] = {
            "app.flag": True,
            "app.level": 7,
            "app.balance": decimal.Decimal("1.50"),
            "app.seen_at": NOW,
            "app.birthday": datetime.date(1990, 2, 14),
            "auth.profiles.display_name": "Ann",
        }
        for name, value in values.items():
            await profiles_unit.set_attr_value("a1", name, value)
        kinds = {name: type(value) for name, value in values.items()}
        got = await profiles_unit.get_attr_values("a1", kinds)
        self.assertEqual(got, values)
        self.assertEqual({name: type(value) for name, value in got.items()}, kinds)
        # those asked alone; one unset is gone
        await profiles_unit.set_attr_value("a1", "app.level", None)
        self.assertEqual(
            await profiles_unit.get_attr_values(
                "a1", {"app.level": int, "app.flag": bool}
            ),
            {"app.flag": True},
        )

    async def test_a_profile_of_none_has_no_value_and_takes_none(self) -> None:
        profiles_unit = self.project.auth.storage.profiles
        self.assertEqual(
            await profiles_unit.get_attr_values("a1", {"app.level": int}), {}
        )
        with self.assertRaises(AuthProfileNotFoundError):
            await profiles_unit.set_attr_value("a1", "app.level", 7)


class AuthIdentitiesStorageContract(BaseAuthContract):
    """The identities of a storage."""

    async def test_an_identifier_gives_its_uid(self) -> None:
        identities = self.project.auth.storage.profiles.identities
        await identities.create(
            AuthIdentity(kind="email", value="a@b.c", profile_uid="a1")
        )
        self.assertEqual(await identities.find_uid("email", "a@b.c"), "a1")

    async def test_an_identifier_is_bound_once_a_kind(self) -> None:
        identities = self.project.auth.storage.profiles.identities
        await identities.create(
            AuthIdentity(kind="email", value="alice", profile_uid="a1")
        )
        await identities.create(
            AuthIdentity(kind="nickname", value="alice", profile_uid="a1")
        )
        with self.assertRaises(AuthIdentityConflictError) as error:
            await identities.create(
                AuthIdentity(kind="email", value="alice", profile_uid="b2")
            )
        self.assertEqual(error.exception.kind, "email")
        self.assertEqual(await identities.find_uid("email", "alice"), "a1")

    async def test_an_unbound_identifier_is_not_found(self) -> None:
        identities = self.project.auth.storage.profiles.identities
        await identities.create(
            AuthIdentity(kind="email", value="a@b.c", profile_uid="a1")
        )
        for kind, value in (("email", "b@b.c"), ("phone", "a@b.c")):
            with self.assertRaises(AuthIdentityNotFoundError) as error:
                await identities.find_uid(kind, value)
            self.assertEqual(error.exception.kind, kind)

    async def test_a_profile_gives_its_identities_in_order(self) -> None:
        identities = self.project.auth.storage.profiles.identities
        bound = [
            AuthIdentity(kind="nickname", value="alice", profile_uid="a1"),
            AuthIdentity(kind="email", value="b@b.c", profile_uid="a1"),
            AuthIdentity(kind="email", value="a@b.c", profile_uid="a1"),
            AuthIdentity(kind="email", value="c@b.c", profile_uid="b2"),
        ]
        for identity in bound:
            await identities.create(identity)
        self.assertEqual(await identities.get_of("a1"), (bound[2], bound[1], bound[0]))
        self.assertEqual(await identities.get_of("c3"), ())

    async def test_of_concurrent_bindings_of_an_identifier_one_wins(self) -> None:
        identities = self.project.auth.storage.profiles.identities
        results = await asyncio.gather(
            *(
                identities.create(
                    AuthIdentity(kind="email", value="a", profile_uid=uid)
                )
                for uid in ("a1", "b2")
            ),
            return_exceptions=True,
        )
        conflicts = [r for r in results if isinstance(r, AuthIdentityConflictError)]
        self.assertEqual(len(conflicts), 1, results)


class AuthPinsStorageContract(BaseAuthContract):
    """The PINs of a storage, one a profile, with the count of their failures."""

    async def test_a_pin_is_given_as_put_with_no_failure(self) -> None:
        pins = self.project.auth.storage.profiles.pins
        await pins.put("a1", "hash-1")
        self.assertEqual(await pins.get("a1"), AuthPin(secret="hash-1"))

    async def test_a_profile_with_no_pin_is_not_found(self) -> None:
        pins = self.project.auth.storage.profiles.pins
        with self.assertRaises(AuthPinNotFoundError) as error:
            await pins.get("b2")
        self.assertEqual(error.exception.uid, "b2")
        self.assertEqual(str(error.exception), "the profile 'b2' has no PIN")
        with self.assertRaises(AuthPinNotFoundError):
            await pins.add_failure("b2")

    async def test_the_failures_are_counted_and_reset(self) -> None:
        pins = self.project.auth.storage.profiles.pins
        await pins.put("a1", "hash-1")
        self.assertEqual(await pins.add_failure("a1"), 1)
        self.assertEqual(await pins.add_failure("a1"), 2)
        self.assertEqual((await pins.get("a1")).failures, 2)
        await pins.reset_failures("a1")
        await pins.reset_failures("b2")  # none, nothing
        self.assertEqual(await pins.get("a1"), AuthPin(secret="hash-1"))

    async def test_failures_counted_at_once_are_all_counted(self) -> None:
        pins = self.project.auth.storage.profiles.pins
        await pins.put("a1", "hash-1")
        counts = await asyncio.gather(*(pins.add_failure("a1") for _ in range(5)))
        self.assertEqual(sorted(counts), [1, 2, 3, 4, 5])

    async def test_a_pin_put_again_replaces_the_old_and_its_failures(self) -> None:
        pins = self.project.auth.storage.profiles.pins
        await pins.put("a1", "hash-1")
        await pins.add_failure("a1")
        await pins.put("a1", "hash-2")
        self.assertEqual(await pins.get("a1"), AuthPin(secret="hash-2"))

    async def test_a_pin_deleted_is_gone_twice_alike(self) -> None:
        pins = self.project.auth.storage.profiles.pins
        await pins.put("a1", "hash-1")
        await pins.delete("a1")
        await pins.delete("a1")
        with self.assertRaises(AuthPinNotFoundError):
            await pins.get("a1")


class AuthSecretsStorageContract(BaseAuthContract):
    """The secrets of a storage, one a profile."""

    async def test_a_secret_is_given_as_put(self) -> None:
        secrets = self.project.auth.storage.profiles.secrets
        await secrets.put("a1", "hash-1")
        await secrets.put("b2", "hash-2")
        self.assertEqual(await secrets.get("a1"), "hash-1")
        self.assertEqual(await secrets.get("b2"), "hash-2")

    async def test_a_secret_put_again_replaces_the_old(self) -> None:
        secrets = self.project.auth.storage.profiles.secrets
        await secrets.put("a1", "hash-1")
        await secrets.put("a1", "hash-2")
        self.assertEqual(await secrets.get("a1"), "hash-2")

    async def test_a_profile_with_no_secret_is_not_found(self) -> None:
        secrets = self.project.auth.storage.profiles.secrets
        await secrets.put("a1", "hash-1")
        with self.assertRaises(AuthSecretNotFoundError) as error:
            await secrets.get("b2")
        self.assertEqual(error.exception.uid, "b2")

    async def test_a_secret_is_replaced_if_it_is_the_one_read(self) -> None:
        secrets = self.project.auth.storage.profiles.secrets
        await secrets.put("a1", "hash-1")
        await secrets.replace("a1", "hash-1", "hash-2")
        self.assertEqual(await secrets.get("a1"), "hash-2")

    async def test_a_secret_changed_meanwhile_is_not_replaced(self) -> None:
        secrets = self.project.auth.storage.profiles.secrets
        await secrets.put("a1", "hash-2")
        for uid in ("a1", "b2"):  # changed, or none
            with self.assertRaises(AuthSecretChangedError) as error:
                await secrets.replace(uid, "hash-1", "hash-3")
            self.assertEqual(error.exception.uid, uid)
            self.assertIn("changed meanwhile", str(error.exception))
        self.assertEqual(await secrets.get("a1"), "hash-2")
        with self.assertRaises(AuthSecretNotFoundError):
            await secrets.get("b2")

    async def test_of_concurrent_replaces_of_a_secret_one_wins(self) -> None:
        secrets = self.project.auth.storage.profiles.secrets
        await secrets.put("a1", "hash-1")
        results = await asyncio.gather(
            *(secrets.replace("a1", "hash-1", new) for new in ("hash-2", "hash-3")),
            return_exceptions=True,
        )
        changed = [r for r in results if isinstance(r, AuthSecretChangedError)]
        self.assertEqual(len(changed), 1, results)
