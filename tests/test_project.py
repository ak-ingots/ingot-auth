import contextlib
import io
import logging
import os
import typing as t
import unittest
from unittest import mock

import ingot_auth
from ingot_auth.__main__ import AuthMemoryProject, main

from tests import CommandsMixin


class ProjectTestCase(CommandsMixin, unittest.TestCase):
    PROJECT = ingot_auth.AuthProject

    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))

    def test_the_configs_of_the_addon_are_read(self) -> None:
        os.environ["INGOT_AUTH_LOGGING_LEVEL"] = "debug"
        code, out = self.run_project("settings", "list")
        self.assertEqual(code, 0)
        self.assertIn("AUTH_LOGGING_LEVEL = DEBUG\n", out)

    def test_the_logging_adds_the_logger_of_the_addon(self) -> None:
        project = AuthMemoryProject()
        project.settings.configs.apply({"AUTH_LOGGING_LEVEL": logging.WARNING})
        loggers = project.logging.build_loggers()
        self.assertEqual(
            loggers["ingot_auth"],
            {"level": logging.WARNING, "handlers": ["default"], "propagate": False},
        )
        self.assertLessEqual({"ingots", "ingot_mail"}, set(loggers))

    def test_the_addon_runs_on_its_own(self) -> None:
        os.environ["INGOT_IS_PRINT_CONFIGS"] = "off"
        os.environ["INGOT_IS_CONFIGURE_LOGGING"] = "off"
        with (
            mock.patch("sys.argv", ["ingot_auth", "logging", "info"]),
            contextlib.redirect_stdout(io.StringIO()) as out,
            self.assertRaises(SystemExit) as exit,
        ):
            main()
        self.assertEqual(exit.exception.code, 0)
        self.assertIn("ingot_auth:", out.getvalue())
