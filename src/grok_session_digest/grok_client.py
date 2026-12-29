"""Minimal xAI Grok chat-completions client using only the standard library."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

DEFAULT_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4"
DEFAULT_TIMEOUT = 120


class GrokAPIError(RuntimeError):
    """Raised when the Grok API request fails."""

    def __init__(self, message: str, *, status: int | None = None, body: str = ""):
        super().__init__(message)
        self.status = status
        self.body = body


def resolve_model(cli_model: str | None = None) -> str:
    if cli_model:
        return cli_model
    return os.environ.get("GROK_MODEL") or DEFAULT_MODEL


def resolve_api_key() -> str:
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise GrokAPIError(
            "XAI_API_KEY is not set. Export your xAI API key before running digest."
        )
    return key


def chat_completions(
    messages: list[dict[str, str]],
    *,
    model: str,
    api_key: str,
    base_url: str = DEFAULT_BASE_URL,
    timeout: int = DEFAULT_TIMEOUT,
    temperature: float = 0.2,
) -> str:
    """POST to ``{base_url}/chat/completions`` and return the assistant text."""
    url = _completions_url(base_url)
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "grok-session-digest/0.1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            status = getattr(response, "status", 200)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        raise GrokAPIError(
            f"Grok API HTTP {exc.code}: {_short_body(body) or exc.reason}",
            status=exc.code,
            body=body,
        ) from exc
    except urllib.error.URLError as exc:
        raise GrokAPIError(f"Grok API request failed: {exc.reason}") from exc

    if status >= 400:
        raise GrokAPIError(f"Grok API HTTP {status}: {_short_body(raw)}", status=status, body=raw)

    try:
        parsed: dict[str, Any] = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GrokAPIError("Grok API returned invalid JSON", body=raw) from exc

    return _extract_content(parsed)


def _completions_url(base_url: str) -> str:
    trimmed = base_url.rstrip("/")
    if trimmed.endswith("/chat/completions"):
        return trimmed
    return trimmed + "/chat/completions"


def _extract_content(parsed: dict[str, Any]) -> str:
    choices = parsed.get("choices")
    if not isinstance(choices, list) or not choices:
        raise GrokAPIError("Grok API response did not include choices", body=json.dumps(parsed))
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    if not isinstance(message, dict):
        raise GrokAPIError("Grok API response choice had no message", body=json.dumps(parsed))
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") in {"text", "output_text"}:
                parts.append(str(block.get("text") or ""))
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    raise GrokAPIError("Grok API response message had no text content", body=json.dumps(parsed))


def _short_body(body: str, limit: int = 400) -> str:
    text = " ".join(body.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"
