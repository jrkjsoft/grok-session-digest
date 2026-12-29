"""Build Grok prompts and produce structured technical digests."""

from __future__ import annotations

from pathlib import Path

from grok_session_digest.discover import discover_session_files
from grok_session_digest.grok_client import (
    DEFAULT_BASE_URL,
    GrokAPIError,
    chat_completions,
    resolve_api_key,
    resolve_model,
)
from grok_session_digest.markdown import render_session
from grok_session_digest.models import Session
from grok_session_digest.parsers.detect import parse_session
from grok_session_digest.timeutil import resolve_timezone

MAX_TRANSCRIPT_CHARS = 80_000

SYSTEM_PROMPT = """You are a senior staff engineer writing a technical digest of an AI coding-assistant session.
Return Markdown only, with exactly these sections and headings:

# Session Digest
## Executive Summary
## Key Technical Decisions
## Commands/Files Touched
## Open Action Items
## Tags

Rules:
- Be specific: name files, commands, APIs, and error messages when they appear.
- Prefer bullet lists under every section except Executive Summary.
- Tags should be a single comma-separated line of short lowercase tokens.
- Do not invent work that is not supported by the transcript.
- If a section has nothing, write "- None noted."
"""


def approx_token_count(text: str) -> int:
    """Rough token estimate: ~4 characters per token."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def build_digest_prompt(transcript: str, *, title: str = "", source: str = "") -> str:
    clipped = transcript
    truncated = False
    if len(clipped) > MAX_TRANSCRIPT_CHARS:
        clipped = clipped[:MAX_TRANSCRIPT_CHARS]
        truncated = True
    header = ["Summarize the following coding-assistant session."]
    if title:
        header.append(f"Title: {title}")
    if source:
        header.append(f"Source: {source}")
    if truncated:
        header.append(
            f"Note: the transcript was truncated to {MAX_TRANSCRIPT_CHARS} characters."
        )
    header.append("")
    header.append("Transcript:")
    header.append(clipped)
    return "\n".join(header)


def load_digest_targets(path: Path) -> list[Session]:
    path = Path(path)
    if path.is_file():
        return [parse_session(path)]
    if not path.is_dir():
        raise FileNotFoundError(f"Input path does not exist: {path}")
    files = discover_session_files(path)
    sessions: list[Session] = []
    for file_path in files:
        try:
            sessions.append(parse_session(file_path))
        except ValueError:
            continue
    if sessions:
        return sessions
    markdown_files = sorted(path.rglob("*.md"))
    return [parse_session(md) for md in markdown_files if md.name != "INDEX.md"]


def render_sessions_for_digest(sessions: list[Session], tz_spec: str | None) -> str:
    tz = resolve_timezone(tz_spec)
    chunks = [render_session(session, tz) for session in sessions]
    return "\n\n---\n\n".join(chunks)


def dry_run_report(prompt: str, *, model: str, base_url: str) -> str:
    user_chars = len(prompt)
    system_chars = len(SYSTEM_PROMPT)
    total_chars = user_chars + system_chars
    lines = [
        "Dry run: no network request was made.",
        f"Model: {model}",
        f"Base URL: {base_url}",
        f"System prompt characters: {system_chars}",
        f"User prompt characters: {user_chars}",
        f"Total characters: {total_chars}",
        f"Approximate tokens: {approx_token_count(SYSTEM_PROMPT) + approx_token_count(prompt)}",
        "",
        "----- constructed prompt -----",
        SYSTEM_PROMPT.rstrip(),
        "",
        prompt,
        "----- end prompt -----",
    ]
    return "\n".join(lines) + "\n"


def generate_digest(
    path: Path,
    *,
    output: Path | None = None,
    dry_run: bool = False,
    model: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
    tz_spec: str | None = None,
) -> str:
    sessions = load_digest_targets(Path(path))
    if not sessions:
        raise FileNotFoundError(f"No session files found under {path}")

    transcript = render_sessions_for_digest(sessions, tz_spec)
    title = sessions[0].title if len(sessions) == 1 else f"{len(sessions)} sessions"
    source = sessions[0].source if len(sessions) == 1 else "mixed"
    prompt = build_digest_prompt(transcript, title=title, source=source)
    resolved_model = resolve_model(model)

    if dry_run:
        report = dry_run_report(prompt, model=resolved_model, base_url=base_url)
        if output is not None:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(report, encoding="utf-8")
        return report

    api_key = resolve_api_key()
    content = chat_completions(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        model=resolved_model,
        api_key=api_key,
        base_url=base_url,
    )
    digest = content.strip() + "\n"
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(digest, encoding="utf-8")
    return digest
