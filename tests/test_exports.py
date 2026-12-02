"""
What a module exports is there: mypy and flake8 read no name of ``__all__``,
so a class moved away leaves it behind, and ``import *`` fails.
"""

import importlib
import pkgutil
import unittest

import ingot_auth


class ExportsTestCase(unittest.TestCase):
    def test_every_name_exported_is_defined(self) -> None:
        for info in pkgutil.walk_packages(ingot_auth.__path__, "ingot_auth."):
            module = importlib.import_module(info.name)
            for name in getattr(module, "__all__", ()):
                with self.subTest(module=info.name, name=name):
                    self.assertTrue(hasattr(module, name))
