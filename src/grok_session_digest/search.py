"""Keyword and regex search across session logs and exported Markdown."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from grok_session_digest.discover import discover_search_files
from grok_session_digest.parsers.detect import detect_format, parse_session
from grok_session_digest.timeutil import format_timestamp, resolve_timezone


@dataclass
class SearchHit:
    path: Path
    timestamp: datetime | None
    snippet: str
    project: str
    source: str
    role: str = ""


def search_sessions(
    query: str,
    *,
    input_path: Path | None = None,
    project: str | None = None,
    limit: int = 20,
    regex: bool = False,
    source: str = "all",
    tz_spec: str | None = None,
    ignore_case: bool = True,
) -> list[SearchHit]:
    if not query:
        raise ValueError("Search query must not be empty")
    flags = re.IGNORECASE if ignore_case else 0
    try:
        pattern = re.compile(query if regex else re.escape(query), flags)
    except re.error as exc:
        raise ValueError(f"Invalid regular expression: {exc}") from exc

    files = discover_search_files(input_path, source=source)
    hits: list[SearchHit] = []
    project_filter = project.lower() if project else None

    for path in files:
        suffix = path.suffix.lower()
        if suffix == ".md":
            file_hits = _search_markdown(path, pattern)
        elif suffix in {".jsonl", ".json"}:
            file_hits = _search_jsonl(path, pattern)
        else:
            continue
        for hit in file_hits:
            if project_filter and project_filter not in hit.project.lower():
                continue
            hits.append(hit)
            if len(hits) >= limit:
                return hits
    return hits


def format_hits(hits: list[SearchHit], tz_spec: str | None = None) -> str:
    tz = resolve_timezone(tz_spec)
    if not hits:
        return "No matches."
    lines: list[str] = []
    for hit in hits:
        stamp = format_timestamp(hit.timestamp, tz) if hit.timestamp else "unknown time"
        role = f" [{hit.role}]" if hit.role else ""
        lines.append(f"{hit.path}:{role} {stamp}")
        lines.append(f"  project={hit.project} source={hit.source}")
        lines.append(f"  {hit.snippet}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _search_jsonl(path: Path, pattern: re.Pattern[str]) -> list[SearchHit]:
    try:
        session = parse_session(path)
    except ValueError:
        return _search_raw_lines(path, pattern)

    hits: list[SearchHit] = []
    for turn in session.turns:
        blobs = [turn.text]
        for call in turn.tool_calls:
            blobs.extend([call.name, call.summary, call.input_text, call.output])
        for blob in blobs:
            if not blob:
                continue
            match = pattern.search(blob)
            if match:
                hits.append(
                    SearchHit(
                        path=path,
                        timestamp=turn.timestamp or session.started_at,
                        snippet=_snippet(blob, match.start(), match.end()),
                        project=session.project,
                        source=session.source,
                        role=turn.role,
                    )
                )
                break
    return hits


def _search_markdown(path: Path, pattern: re.Pattern[str]) -> list[SearchHit]:
    text = path.read_text(encoding="utf-8", errors="replace")
    project = _project_from_markdown(path, text)
    source = _source_from_markdown(text)
    hits: list[SearchHit] = []
    current_stamp: datetime | None = None
    current_role = ""
    # Search line by line so snippets stay readable, but keep heading context.
    heading_re = re.compile(
        r"^##\s+(User|Assistant|User command|Note|Tool result)\s+·\s+(.+)$"
    )
    for line in text.splitlines():
        heading = heading_re.match(line)
        if heading:
            current_role = heading.group(1)
            current_stamp = _parse_heading_time(heading.group(2))
        match = pattern.search(line)
        if match:
            hits.append(
                SearchHit(
                    path=path,
                    timestamp=current_stamp,
                    snippet=_snippet(line, match.start(), match.end()),
                    project=project,
                    source=source,
                    role=current_role,
                )
            )
    return hits


def _search_raw_lines(path: Path, pattern: re.Pattern[str]) -> list[SearchHit]:
    hits: list[SearchHit] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            match = pattern.search(line)
            if match:
                hits.append(
                    SearchHit(
                        path=path,
                        timestamp=None,
                        snippet=_snippet(line.strip(), match.start(), match.end()),
                        project=path.parent.name,
                        source=detect_format(path) or "unknown",
                    )
                )
    return hits


def _snippet(text: str, start: int, end: int, radius: int = 60) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    snippet = text[left:right].replace("\n", " ")
    snippet = " ".join(snippet.split())
    if left > 0:
        snippet = "…" + snippet
    if right < len(text):
        snippet = snippet + "…"
    return snippet


def _project_from_markdown(path: Path, text: str) -> str:
    match = re.search(r"^- Project: `([^`]+)`", text, re.MULTILINE)
    if match:
        return match.group(1)
    # exported layout: <project>/<date>/file.md
    if path.parent.parent.name and path.parent.parent.name not in {".", ""}:
        return path.parent.parent.name
    return path.parent.name


def _source_from_markdown(text: str) -> str:
    match = re.search(r"^- Source: (.+)$", text, re.MULTILINE)
    if match:
        return match.group(1).strip()
    return "markdown"


def _parse_heading_time(label: str) -> datetime | None:
    from datetime import timezone

    from grok_session_digest.timeutil import parse_timestamp, resolve_timezone

    # Headings look like "2026-03-15 18:22:01 UTC+8".
    parts = label.strip().rsplit(" ", 1)
    if len(parts) != 2:
        return parse_timestamp(label)
    stamp, tz_label = parts
    parsed = parse_timestamp(stamp.replace(" ", "T"))
    if parsed is None:
        return None
    try:
        tz = resolve_timezone(tz_label)
    except ValueError:
        return parsed
    wall = parsed.replace(tzinfo=None)
    return wall.replace(tzinfo=tz).astimezone(timezone.utc)
