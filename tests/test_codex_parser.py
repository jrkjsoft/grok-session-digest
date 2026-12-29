"""Tests for Codex CLI JSONL parsing."""

import unittest

from grok_session_digest.parsers.codex import parse_codex_session
from grok_session_digest.parsers.detect import detect_format
try:
    from tests.helpers import CODEX_FIXTURE
except ImportError:
    from helpers import CODEX_FIXTURE


class CodexParserTests(unittest.TestCase):
    def test_detects_codex_format(self) -> None:
        self.assertEqual(detect_format(CODEX_FIXTURE), "codex")

    def test_parses_meta_and_skips_developer_role(self) -> None:
        session = parse_codex_session(CODEX_FIXTURE)
        self.assertEqual(session.source, "codex")
        self.assertEqual(session.session_id, "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d")
        self.assertEqual(session.project, "example-cli-tool")
        self.assertEqual(session.cwd, "/home/dev/example-cli-tool")
        self.assertEqual(session.model, "gpt-5.2-codex")
        texts = [turn.text for turn in session.turns]
        self.assertTrue(any("--json flag" in text for text in texts))
        self.assertFalse(any("sandbox policy" in text for text in texts))
        self.assertFalse(any("environment_context" in text for text in texts))

    def test_pairs_function_calls_by_call_id(self) -> None:
        session = parse_codex_session(CODEX_FIXTURE)
        calls = [call for turn in session.turns for call in turn.tool_calls]
        names = [call.name for call in calls]
        self.assertIn("exec_command", names)
        self.assertIn("apply_patch", names)
        read_call = next(call for call in calls if call.call_id == "call_read_cli")
        self.assertIn("src/cli.py", read_call.summary)
        self.assertIn("build_parser", read_call.output)
        run_call = next(call for call in calls if call.call_id == "call_run_status")
        self.assertIn("--json", run_call.summary)
        self.assertIn('"ok": true', run_call.output)

    def test_title_comes_from_first_user_prompt(self) -> None:
        session = parse_codex_session(CODEX_FIXTURE)
        self.assertIn("--json flag", session.title)


if __name__ == "__main__":
    unittest.main()
