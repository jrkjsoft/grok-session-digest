"""CLI integration tests for export, search, and digest --dry-run."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from grok_session_digest.cli import main
try:
    from tests.helpers import CLAUDE_FIXTURE, EXAMPLES
except ImportError:
    from helpers import CLAUDE_FIXTURE, EXAMPLES


class CLITests(unittest.TestCase):
    def test_help_and_version(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            with self.assertRaises(SystemExit) as ctx:
                main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("0.1.0", stdout.getvalue())

    def test_export_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "export"
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = main(
                    [
                        "export",
                        "--input",
                        str(EXAMPLES),
                        "--output",
                        str(output),
                        "--tz",
                        "UTC+8",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("Exported 2 session(s)", stdout.getvalue())
            self.assertTrue((output / "INDEX.md").is_file())
            exported = list(output.rglob("*.md"))
            self.assertGreaterEqual(len(exported), 3)

    def test_search_cli(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = main(
                [
                    "search",
                    "health",
                    "--input",
                    str(EXAMPLES),
                    "--project",
                    "example-todo-api",
                    "--limit",
                    "5",
                    "--tz",
                    "UTC+8",
                ]
            )
        self.assertEqual(code, 0)
        text = stdout.getvalue()
        self.assertIn("example-todo-api", text)
        self.assertIn("health", text.lower())

    def test_search_cli_no_matches(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = main(
                ["search", "definitely-not-present-xyz", "--input", str(EXAMPLES)]
            )
        self.assertEqual(code, 1)
        self.assertIn("No matches.", stdout.getvalue())

    def test_digest_dry_run_cli(self) -> None:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("XAI_API_KEY", None)
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(
                    [
                        "digest",
                        str(CLAUDE_FIXTURE),
                        "--dry-run",
                        "--tz",
                        "UTC+8",
                    ]
                )
        self.assertEqual(code, 0)
        text = stdout.getvalue()
        self.assertIn("Dry run", text)
        self.assertIn("Approximate tokens:", text)
        self.assertIn("User prompt characters:", text)

    def test_digest_missing_key_cli(self) -> None:
        stderr = io.StringIO()
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("XAI_API_KEY", None)
            with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
                code = main(["digest", str(CLAUDE_FIXTURE)])
        self.assertEqual(code, 2)
        self.assertIn("XAI_API_KEY", stderr.getvalue())

    def test_invalid_timezone(self) -> None:
        stderr = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            code = main(
                [
                    "export",
                    "--input",
                    str(EXAMPLES),
                    "--output",
                    "/tmp/unused-grok-digest",
                    "--tz",
                    "Not/AZone",
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("Unknown timezone", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
