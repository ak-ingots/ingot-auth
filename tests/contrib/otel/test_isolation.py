"""The core of the auth knows nothing of the contrib of OpenTelemetry."""

import subprocess
import sys
import textwrap
import unittest


class IsolationTestCase(unittest.TestCase):
    def test_the_core_imports_neither_the_contrib_nor_the_addon(self) -> None:
        code = textwrap.dedent("""
            import importlib
            import importlib.abc
            import pkgutil
            import sys

            BLOCKED = ("ingot_otel", "ingot_auth.contrib.otel")

            class Blocker(importlib.abc.MetaPathFinder):
                def find_spec(self, name, path=None, target=None):
                    for blocked in BLOCKED:
                        if name == blocked or name.startswith(blocked + "."):
                            raise ModuleNotFoundError(f"blocked {name}", name=name)

            sys.meta_path.insert(0, Blocker())
            import ingot_auth

            failed = []
            for info in pkgutil.walk_packages(ingot_auth.__path__, "ingot_auth."):
                if info.name.startswith("ingot_auth.contrib"):
                    continue
                try:
                    importlib.import_module(info.name)
                except Exception as error:
                    failed.append(f"{info.name}: {error!r}")
            print("\\n".join(failed))
            leaked = [
                name
                for name in sys.modules
                if any(name == b or name.startswith(b + ".") for b in BLOCKED)
            ]
            print("leaked", leaked)
            """)
        done = subprocess.run(
            [sys.executable, "-I", "-c", code],
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(
            (done.returncode, done.stdout.strip()), (0, "leaked []"), done.stderr
        )
