"""Tests for Markdown export and INDEX.md generation."""

import tempfile
import unittest
from pathlib import Path

from grok_session_digest.export import export_sessions
from grok_session_digest.markdown import render_session
from grok_session_digest.models import Session, ToolCall, Turn
from grok_session_digest.parsers.claude import parse_claude_session
from grok_session_digest.timeutil import resolve_timezone
try:
    from tests.helpers import CLAUDE_FIXTURE, CODEX_FIXTURE, EXAMPLES
except ImportError:
    from helpers import CLAUDE_FIXTURE, CODEX_FIXTURE, EXAMPLES


class ExportTests(unittest.TestCase):
    def test_render_strips_noise_and_collapses_long_output(self) -> None:
        session = parse_claude_session(CLAUDE_FIXTURE)
        markdown = render_session(session, resolve_timezone("UTC+8"))
        self.assertIn("# Add a health check endpoint", markdown)
        self.assertIn("## User · 2026-03-15 10:22:01 UTC+8", markdown)
        self.assertNotIn("<system-reminder>", markdown)
        self.assertIn("**Tool:** `Read`", markdown)
        self.assertIn("<details>", markdown)
        self.assertIn("Tool output", markdown)
        self.assertIn("/cost", markdown)

    def test_export_groups_by_project_and_date_and_writes_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            written = export_sessions(
                input_path=EXAMPLES,
                output_dir=output,
                tz_spec="UTC+8",
            )
            index = output / "INDEX.md"
            self.assertTrue(index.is_file())
            index_text = index.read_text(encoding="utf-8")
            self.assertIn("example-todo-api", index_text)
            self.assertIn("example-cli-tool", index_text)
            self.assertIn("Claude Code", index_text)
            self.assertIn("Codex CLI", index_text)

            claude_md = list(output.glob("example-todo-api/*/*.md"))
            codex_md = list(output.glob("example-cli-tool/*/*.md"))
            self.assertEqual(len(claude_md), 1)
            self.assertEqual(len(codex_md), 1)
            self.assertTrue(any(path.name == "INDEX.md" for path in written))

            claude_text = claude_md[0].read_text(encoding="utf-8")
            self.assertIn("health check", claude_text.lower())
            self.assertNotIn("system-reminder", claude_text)

            # Fixture timestamps: Claude is 02:22Z -> 10:22 UTC+8; Codex is 10:22Z.
            self.assertIn("2026-03-15", str(claude_md[0]))
            self.assertTrue(CLAUDE_FIXTURE.is_file())
            self.assertTrue(CODEX_FIXTURE.is_file())

    def test_long_tool_output_collapses_even_without_fixture_padding(self) -> None:
        session = Session(
            source="claude",
            session_id="demo",
            project="demo",
            source_path=CLAUDE_FIXTURE,
            title="Long output",
        )
        session.turns.append(
            Turn(
                role="assistant",
                tool_calls=[
                    ToolCall(
                        name="Bash",
                        summary="pytest -q",
                        output="\n".join(f"log line {i}" for i in range(45)),
                    )
                ],
            )
        )
        markdown = render_session(session, resolve_timezone("UTC"))
        self.assertIn("<details>", markdown)
        self.assertIn("Tool output (45 lines)", markdown)


if __name__ == "__main__":
    unittest.main()
