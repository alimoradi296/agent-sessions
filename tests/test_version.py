"""CLI version string."""

import subprocess
import sys
import unittest

from agent_sessions import __version__
from agent_sessions._version import __version__ as version_module


class VersionTests(unittest.TestCase):
    def test_version_single_source(self):
        self.assertEqual(__version__, version_module)

    def test_version_is_pep440_numeric(self):
        parts = __version__.split(".")
        self.assertGreaterEqual(len(parts), 2)
        self.assertTrue(all(part.isdigit() for part in parts))

    def test_cli_version_flag(self):
        proc = subprocess.run(
            [sys.executable, "-m", "agent_sessions", "--version"],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn(__version__, proc.stdout)
        self.assertIn("agent-sessions", proc.stdout)


if __name__ == "__main__":
    unittest.main()