"""
The format of the tokens, a contract with the layer of routing that no type
checker holds (ADR 0021): a change of it breaks a gateway, and signs every
user out unless it is a new version.
"""

import os
import typing as t
import unittest
from unittest import mock

from ingot_auth.__main__ import AuthMemoryProject
from ingot_auth.settings import AuthConfigs
from ingot_auth.storages import AuthSessionNotFoundError
from ingot_auth.tokens import build_token, get_token_region


class TokensTestCase(unittest.TestCase):
    def test_a_token_is_its_version_its_region_and_its_secret(self) -> None:
        token = build_token("eu-west")
        self.assertRegex(token, r"\A1\.eu-west\.[A-Za-z0-9_-]{43}\Z")
        self.assertEqual(get_token_region(token), "eu-west")

    def test_a_token_of_another_format_has_no_region(self) -> None:
        for token in ("", "abc", "2.eu.secret", "1.eu", "1..secret", "1.eu."):
            with self.subTest(token=token):
                self.assertIsNone(get_token_region(token))


class RegionTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))

    async def test_a_session_tells_the_region_of_its_process(self) -> None:
        project = AuthMemoryProject()
        configs = project.settings.configs
        values = {"AUTH_REGION": "eu-2"}  # as the deployment sets it
        self.enterContext(mock.patch.object(configs, "_configs_values", values))
        sessions_unit = project.auth.sessions
        opened = await sessions_unit.open("a1", "nickname")
        self.assertEqual(get_token_region(opened.token), "eu-2")
        await sessions_unit.authenticate(opened.token)
        # another region, the same secret: no session there
        _, _, secret = opened.token.split(".")
        with self.assertRaises(AuthSessionNotFoundError):
            await sessions_unit.authenticate(f"1.us-1.{secret}")

    def test_a_region_not_a_word_is_refused(self) -> None:
        # a source giving one is warned of and ignored by the settings of ingots
        config = AuthConfigs.AUTH_REGION
        for region in ("eu.west", "EU", "-eu", "eu-", ""):
            with self.subTest(region=region):
                with self.assertRaises(ValueError):
                    config.validate(region)
        config.validate("eu-west-2")
