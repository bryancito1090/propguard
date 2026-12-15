import json
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import propguard
from propguard import cli

ROOT = Path(__file__).resolve().parents[1]
SERVER_NAME = "io.github.bryancito1090/propguard"


class CliTests(unittest.TestCase):
    def test_mcp_subcommand_starts_the_stdio_server(self):
        with mock.patch("propguard.mcp_server.main") as run:
            self.assertEqual(cli.main(["mcp"]), 0)
        run.assert_called_once_with()

    def test_no_subcommand_prints_usage_and_exits_2(self):
        result = subprocess.run([sys.executable, "-m", "propguard.cli"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage: propguard", result.stderr)


@unittest.skipUnless((ROOT / "server.json").exists(), "source checkout only")
class RegistryMetadataTests(unittest.TestCase):
    def test_server_json_matches_package_version_and_readme_marker(self):
        server = json.loads((ROOT / "server.json").read_text())
        project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
        self.assertEqual(server["name"], SERVER_NAME)
        self.assertLessEqual(len(server["description"]), 100)
        self.assertEqual(server["version"], project["version"])
        self.assertEqual(server["version"], propguard.__version__)
        package = server["packages"][0]
        self.assertEqual((package["identifier"], package["version"]), ("propguard", project["version"]))
        self.assertEqual(package["packageArguments"], [{"type": "positional", "value": "mcp"}])
        self.assertIn(f"<!-- mcp-name: {SERVER_NAME} -->", (ROOT / "README.md").read_text())


if __name__ == "__main__":
    unittest.main()
