"""Tests for keyword/regex search and project filtering."""

import tempfile
import unittest
from pathlib import Path

from grok_session_digest.export import export_sessions
from grok_session_digest.search import search_sessions
try:
    from tests.helpers import EXAMPLES
except ImportError:
    from helpers import EXAMPLES


class SearchTests(unittest.TestCase):
    def test_keyword_search_on_jsonl(self) -> None:
        hits = search_sessions("health", input_path=EXAMPLES, limit=10)
        self.assertTrue(hits)
        self.assertTrue(any("health" in hit.snippet.lower() for hit in hits))
        self.assertTrue(any(hit.project == "example-todo-api" for hit in hits))

    def test_project_filter(self) -> None:
        hits = search_sessions(
            "status",
            input_path=EXAMPLES,
            project="example-cli-tool",
            limit=10,
        )
        self.assertTrue(hits)
        self.assertTrue(all("example-cli-tool" in hit.project for hit in hits))
        missed = search_sessions(
            "health",
            input_path=EXAMPLES,
            project="example-cli-tool",
            limit=10,
        )
        self.assertEqual(missed, [])

    def test_regex_and_limit(self) -> None:
        hits = search_sessions(
            r"GET /health|--json",
            input_path=EXAMPLES,
            regex=True,
            limit=1,
        )
        self.assertEqual(len(hits), 1)

    def test_search_exported_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "exported"
            export_sessions(input_path=EXAMPLES, output_dir=output, tz_spec="UTC+8")
            hits = search_sessions("pytest", input_path=output, limit=5, tz_spec="UTC+8")
            self.assertTrue(hits)
            self.assertTrue(any(hit.path.suffix == ".md" for hit in hits))
            stamps = [hit.timestamp for hit in hits if hit.timestamp is not None]
            self.assertTrue(stamps)
            self.assertEqual(stamps[0].hour, 2)

    def test_invalid_regex(self) -> None:
        with self.assertRaises(ValueError):
            search_sessions("(", input_path=EXAMPLES, regex=True)


if __name__ == "__main__":
    unittest.main()
