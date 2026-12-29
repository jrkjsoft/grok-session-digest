"""Tests for Claude Code JSONL parsing."""

import unittest

from grok_session_digest.parsers.claude import parse_claude_session
from grok_session_digest.parsers.detect import detect_format
try:
    from tests.helpers import CLAUDE_FIXTURE
except ImportError:
    from helpers import CLAUDE_FIXTURE


class ClaudeParserTests(unittest.TestCase):
    def test_detects_claude_format(self) -> None:
        self.assertEqual(detect_format(CLAUDE_FIXTURE), "claude")

    def test_parses_project_title_and_turns(self) -> None:
        session = parse_claude_session(CLAUDE_FIXTURE)
        self.assertEqual(session.source, "claude")
        self.assertEqual(session.project, "example-todo-api")
        self.assertEqual(session.title, "Add a health check endpoint")
        self.assertEqual(session.cwd, "/home/dev/example-todo-api")
        self.assertTrue(session.turns)
        self.assertEqual(session.turns[0].role, "user")
        self.assertIn("GET /health", session.turns[0].text)
        self.assertNotIn("system-reminder", session.turns[0].text)
        self.assertNotIn("Follow the repository style guide", session.turns[0].text)

    def test_pairs_tool_calls_with_results(self) -> None:
        session = parse_claude_session(CLAUDE_FIXTURE)
        read_turns = [
            turn
            for turn in session.turns
            if any(call.name == "Read" for call in turn.tool_calls)
        ]
        self.assertEqual(len(read_turns), 1)
        call = read_turns[0].tool_calls[0]
        self.assertEqual(call.summary, "/home/dev/example-todo-api/src/app.py")
        self.assertIn("FastAPI", call.output)

        bash_turns = [
            turn
            for turn in session.turns
            if any(call.name == "Bash" for call in turn.tool_calls)
        ]
        self.assertEqual(len(bash_turns), 1)
        bash = bash_turns[0].tool_calls[0]
        self.assertIn("pytest", bash.summary)
        self.assertIn("1 passed", bash.output)

    def test_reconstructs_slash_command_and_skips_thinking(self) -> None:
        session = parse_claude_session(CLAUDE_FIXTURE)
        commands = [turn for turn in session.turns if turn.kind == "command"]
        self.assertEqual(commands[0].text, "/cost")
        joined = session.transcript_text()
        self.assertNotIn("opaque", joined)
        self.assertNotIn("I should inspect the existing app", joined)


if __name__ == "__main__":
    unittest.main()
