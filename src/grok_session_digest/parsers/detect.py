"""Detect session format and dispatch to the matching parser."""

from __future__ import annotations

from pathlib import Path

from grok_session_digest.jsonl import peek_objects
from grok_session_digest.models import Session
from grok_session_digest.parsers.claude import parse_claude_session
from grok_session_digest.parsers.codex import parse_codex_session

CLAUDE_TYPES = {
    "user",
    "assistant",
    "system",
    "summary",
    "file-history-snapshot",
    "ai-title",
    "custom-title",
    "progress",
}
CODEX_TYPES = {
    "session_meta",
    "response_item",
    "event_msg",
    "turn_context",
    "compacted",
    "token_usage_record",
}


def detect_format(path: Path) -> str | None:
    """Return ``claude``, ``codex``, or ``None`` if the file is unrecognized."""
    suffix = path.suffix.lower()
    if suffix == ".md":
        return "markdown"
    if suffix not in {".jsonl", ".json"}:
        return None

    objects = peek_objects(path)
    if not objects:
        return None

    claude_hits = 0
    codex_hits = 0
    for obj in objects:
        rec_type = obj.get("type")
        if rec_type in CODEX_TYPES or (
            "payload" in obj and rec_type in CODEX_TYPES | {None}
        ):
            if rec_type in CODEX_TYPES or isinstance(obj.get("payload"), dict):
                if rec_type in CODEX_TYPES:
                    codex_hits += 1
        if rec_type in CLAUDE_TYPES and ("message" in obj or "sessionId" in obj or rec_type in {"ai-title", "custom-title"}):
            claude_hits += 1
        if rec_type in {"user", "assistant"} and "message" in obj:
            claude_hits += 1

    if codex_hits > claude_hits:
        return "codex"
    if claude_hits > 0:
        return "claude"
    if any(obj.get("type") == "session_meta" for obj in objects):
        return "codex"
    return None


def parse_session(path: Path) -> Session:
    fmt = detect_format(path)
    if fmt == "codex":
        return parse_codex_session(path)
    if fmt == "claude":
        return parse_claude_session(path)
    if fmt == "markdown":
        return _session_from_markdown(path)
    raise ValueError(f"Unrecognized session format: {path}")


def _session_from_markdown(path: Path) -> Session:
    text = path.read_text(encoding="utf-8", errors="replace")
    title = path.stem
    for line in text.splitlines():
        if line.startswith("# "):
            title = line[2:].strip() or title
            break
    from grok_session_digest.models import Turn

    session = Session(
        source="markdown",
        session_id=path.stem,
        project=path.parent.parent.name if path.parent.parent.name else path.parent.name,
        source_path=path,
        title=title,
    )
    session.turns.append(Turn(role="assistant", text=text))
    return session
