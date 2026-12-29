"""Tests for Grok digest generation, dry-run, and API error handling."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

from grok_session_digest.digest import (
    approx_token_count,
    build_digest_prompt,
    generate_digest,
)
from grok_session_digest.grok_client import GrokAPIError, chat_completions
try:
    from tests.helpers import CLAUDE_FIXTURE
except ImportError:
    from helpers import CLAUDE_FIXTURE


class _FakeResponse:
    def __init__(self, payload: dict, status: int = 200):
        self._payload = json.dumps(payload).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class DigestTests(unittest.TestCase):
    def test_approx_token_count(self) -> None:
        self.assertEqual(approx_token_count(""), 0)
        self.assertEqual(approx_token_count("abcd"), 1)
        self.assertEqual(approx_token_count("abcde"), 2)

    def test_dry_run_prints_prompt_without_network(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("XAI_API_KEY", None)
            with mock.patch("urllib.request.urlopen") as urlopen:
                report = generate_digest(CLAUDE_FIXTURE, dry_run=True, tz_spec="UTC+8")
                urlopen.assert_not_called()
        self.assertIn("Dry run: no network request was made.", report)
        self.assertIn("Approximate tokens:", report)
        self.assertIn("constructed prompt", report)
        self.assertIn("Executive Summary", report)
        self.assertIn("health", report.lower())
        self.assertIn("grok-4", report)

    def test_digest_calls_mocked_api_and_writes_output(self) -> None:
        payload = {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": (
                            "# Session Digest\n\n"
                            "## Executive Summary\nAdded /health.\n\n"
                            "## Key Technical Decisions\n- Used FastAPI.\n\n"
                            "## Commands/Files Touched\n- src/app.py\n\n"
                            "## Open Action Items\n- Document the endpoint.\n\n"
                            "## Tags\nfastapi, health-check\n"
                        ),
                    }
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "digest.md"
            with mock.patch.dict(os.environ, {"XAI_API_KEY": "test-key"}):
                with mock.patch(
                    "urllib.request.urlopen", return_value=_FakeResponse(payload)
                ) as urlopen:
                    result = generate_digest(
                        CLAUDE_FIXTURE,
                        output=output,
                        model="grok-4",
                        tz_spec="UTC",
                    )
            self.assertTrue(urlopen.called)
            request = urlopen.call_args[0][0]
            self.assertEqual(request.full_url, "https://api.x.ai/v1/chat/completions")
            self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
            body = json.loads(request.data.decode("utf-8"))
            self.assertEqual(body["model"], "grok-4")
            self.assertIn("Executive Summary", result)
            self.assertTrue(output.is_file())
            self.assertIn("health-check", output.read_text(encoding="utf-8"))

    def test_missing_api_key(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("XAI_API_KEY", None)
            with self.assertRaises(GrokAPIError) as ctx:
                generate_digest(CLAUDE_FIXTURE, dry_run=False)
            self.assertIn("XAI_API_KEY", str(ctx.exception))

    def test_http_error_is_wrapped(self) -> None:
        error = HTTPError(
            url="https://api.x.ai/v1/chat/completions",
            code=401,
            msg="Unauthorized",
            hdrs=None,
            fp=io.BytesIO(b'{"error":"invalid api key"}'),
        )
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(GrokAPIError) as ctx:
                chat_completions(
                    [{"role": "user", "content": "hi"}],
                    model="grok-4",
                    api_key="bad",
                )
        self.assertEqual(ctx.exception.status, 401)
        self.assertIn("401", str(ctx.exception))

    def test_custom_base_url_and_model_env(self) -> None:
        payload = {"choices": [{"message": {"content": "ok"}}]}
        with mock.patch.dict(os.environ, {"XAI_API_KEY": "k", "GROK_MODEL": "grok-4-fast"}):
            with mock.patch(
                "urllib.request.urlopen", return_value=_FakeResponse(payload)
            ) as urlopen:
                generate_digest(
                    CLAUDE_FIXTURE,
                    base_url="https://example.invalid/v1",
                )
        request = urlopen.call_args[0][0]
        self.assertEqual(request.full_url, "https://example.invalid/v1/chat/completions")
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["model"], "grok-4-fast")

    def test_prompt_includes_required_sections_instruction(self) -> None:
        prompt = build_digest_prompt("User: hello", title="Demo", source="claude")
        self.assertIn("Title: Demo", prompt)
        self.assertIn("User: hello", prompt)


if __name__ == "__main__":
    unittest.main()
