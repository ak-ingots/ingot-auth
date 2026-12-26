"""
What a module exports is there: mypy and flake8 read no name of ``__all__``,
so a class moved away leaves it behind, and ``import *`` fails.
"""

import pkgutil
import unittest

import ingot_auth


class ExportsTestCase(unittest.TestCase):
    def test_every_name_exported_is_defined(self) -> None:
        for info in pkgutil.walk_packages(ingot_auth.__path__, "ingot_auth."):
            with self.subTest(module=info.name):
                exec(f"from {info.name} import *", {})
