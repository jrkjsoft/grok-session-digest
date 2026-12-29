"""Render normalized sessions as clean Markdown."""

from __future__ import annotations

from datetime import tzinfo

from grok_session_digest.models import Session, ToolCall, Turn
from grok_session_digest.timeutil import format_timestamp

LONG_OUTPUT_LINES = 40
LONG_OUTPUT_CHARS = 2000


def render_session(session: Session, tz: tzinfo) -> str:
    lines: list[str] = [
        f"# {session.title or session.session_id}",
        "",
        f"- Source: {_source_label(session.source)}",
        f"- Project: `{session.project}`",
        f"- Session: `{session.session_id}`",
        f"- Started: {format_timestamp(session.started_at, tz)}",
    ]
    if session.ended_at and session.ended_at != session.started_at:
        lines.append(f"- Ended: {format_timestamp(session.ended_at, tz)}")
    if session.cwd:
        lines.append(f"- Working directory: `{session.cwd}`")
    if session.model:
        lines.append(f"- Model: `{session.model}`")
    lines.append(f"- Origin file: `{session.source_path}`")
    lines.append("")

    if not session.turns:
        lines.append("_No conversational turns were found in this session._")
        lines.append("")
        return "\n".join(lines)

    for turn in session.turns:
        lines.extend(_render_turn(turn, tz))
    return "\n".join(lines).rstrip() + "\n"


def render_index(sessions: list[tuple[Session, str]], tz: tzinfo) -> str:
    """Render INDEX.md. *sessions* is ``(session, relative_markdown_path)``."""
    lines = [
        "# Session Index",
        "",
        f"{len(sessions)} session(s) exported.",
        "",
    ]
    grouped: dict[str, list[tuple[Session, str]]] = {}
    for session, rel in sessions:
        grouped.setdefault(session.project, []).append((session, rel))

    for project in sorted(grouped):
        lines.append(f"## {project}")
        lines.append("")
        lines.append("| Date | Source | Title | File |")
        lines.append("| --- | --- | --- | --- |")
        rows = sorted(
            grouped[project],
            key=lambda item: (
                item[0].started_at.isoformat() if item[0].started_at else "",
                item[1],
            ),
        )
        for session, rel in rows:
            date = format_timestamp(session.started_at, tz, with_seconds=False)
            title = (session.title or session.session_id).replace("|", "\\|")
            lines.append(
                f"| {date} | {_source_label(session.source)} | {title} | [{rel}]({rel}) |"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _render_turn(turn: Turn, tz: tzinfo) -> list[str]:
    stamp = format_timestamp(turn.timestamp, tz)
    heading = _role_heading(turn)
    lines = [f"## {heading} · {stamp}", ""]
    if turn.text:
        lines.append(turn.text.rstrip())
        lines.append("")
    for call in turn.tool_calls:
        lines.extend(_render_tool(call))
    return lines


def _role_heading(turn: Turn) -> str:
    if turn.kind == "command":
        return "User command"
    if turn.kind == "note" and turn.role == "system":
        return "Note"
    labels = {
        "user": "User",
        "assistant": "Assistant",
        "tool": "Tool result",
        "system": "Note",
    }
    return labels.get(turn.role, turn.role.title())


def _render_tool(call: ToolCall) -> list[str]:
    summary = f" — `{call.summary}`" if call.summary else ""
    status = " (error)" if call.is_error else ""
    lines = [f"**Tool:** `{call.name}`{summary}{status}", ""]
    if call.input_text and not call.summary:
        lines.append("```")
        lines.append(call.input_text.rstrip())
        lines.append("```")
        lines.append("")
    elif call.input_text and call.name in {"Write", "Edit"}:
        # Keep a short preview of edits without dumping entire files twice.
        preview = call.input_text
        if _is_long(preview):
            lines.extend(_details("Tool input", preview))
        else:
            lines.append("```json")
            lines.append(preview.rstrip())
            lines.append("```")
            lines.append("")
    if call.output:
        if _is_long(call.output):
            line_count = call.output.count("\n") + 1
            lines.extend(_details(f"Tool output ({line_count} lines)", call.output))
        else:
            lines.append("```")
            lines.append(call.output.rstrip())
            lines.append("```")
            lines.append("")
    return lines


def _details(summary: str, body: str) -> list[str]:
    return [
        "<details>",
        f"<summary>{summary}</summary>",
        "",
        "```",
        body.rstrip(),
        "```",
        "",
        "</details>",
        "",
    ]


def _is_long(text: str) -> bool:
    return text.count("\n") + 1 > LONG_OUTPUT_LINES or len(text) > LONG_OUTPUT_CHARS


def _source_label(source: str) -> str:
    return {
        "claude": "Claude Code",
        "codex": "Codex CLI",
        "markdown": "Markdown",
    }.get(source, source)
