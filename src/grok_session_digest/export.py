"""Export sessions to Markdown grouped by project and date."""

from __future__ import annotations

import re
from datetime import tzinfo
from pathlib import Path

from grok_session_digest.discover import discover_session_files
from grok_session_digest.markdown import render_index, render_session
from grok_session_digest.models import Session
from grok_session_digest.parsers.detect import parse_session
from grok_session_digest.timeutil import resolve_timezone

_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


def export_sessions(
    *,
    input_path: Path | None,
    output_dir: Path,
    tz_spec: str | None = None,
    source: str = "all",
) -> list[Path]:
    tz = resolve_timezone(tz_spec)
    files = discover_session_files(input_path, source=source)
    output_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    index_rows: list[tuple[Session, str]] = []

    for path in files:
        try:
            session = parse_session(path)
        except ValueError:
            continue
        if session.source == "markdown":
            continue
        rel = _relative_export_path(session, tz)
        dest = output_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(render_session(session, tz), encoding="utf-8")
        written.append(dest)
        index_rows.append((session, rel.as_posix()))

    index_path = output_dir / "INDEX.md"
    index_path.write_text(render_index(index_rows, tz), encoding="utf-8")
    written.append(index_path)
    return written


def _relative_export_path(session: Session, tz: tzinfo) -> Path:
    project = _safe_name(session.project) or "unknown-project"
    if session.started_at is not None:
        date_key = session.started_at.astimezone(tz).strftime("%Y-%m-%d")
    else:
        date_key = "unknown-date"
    short_id = _safe_name(session.session_id)[:48] or "session"
    filename = f"{session.source}-{short_id}.md"
    return Path(project) / date_key / filename


def _safe_name(value: str) -> str:
    cleaned = _SAFE_RE.sub("-", value.strip()).strip("-._")
    return cleaned or "unnamed"
