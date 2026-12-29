"""Parse Claude Code ``.jsonl`` session transcripts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from grok_session_digest.jsonl import iter_jsonl
from grok_session_digest.models import Session, ToolCall, Turn
from grok_session_digest.sanitize import (
    extract_local_command_output,
    extract_slash_command,
    strip_harness_noise,
)
from grok_session_digest.timeutil import parse_timestamp


def parse_claude_session(path: Path) -> Session:
    session = Session(
        source="claude",
        session_id=path.stem,
        project=_project_from_path(path),
        source_path=path,
    )
    pending_tools: dict[str, ToolCall] = {}
    title = ""

    for _, record in iter_jsonl(path):
        rec_type = record.get("type")
        if rec_type == "custom-title" and record.get("customTitle"):
            title = str(record["customTitle"]).strip() or title
            continue
        if rec_type == "ai-title" and record.get("aiTitle") and not title:
            title = str(record["aiTitle"]).strip()
            continue
        if rec_type not in {"user", "assistant"}:
            continue

        if record.get("sessionId"):
            session.session_id = str(record["sessionId"])
        if record.get("cwd"):
            session.cwd = str(record["cwd"])
            session.project = _project_from_cwd(session.cwd) or session.project

        timestamp = parse_timestamp(record.get("timestamp"))
        if timestamp is not None:
            if session.started_at is None:
                session.started_at = timestamp
            session.ended_at = timestamp

        message = record.get("message") or {}
        if rec_type == "assistant":
            if message.get("model"):
                session.model = str(message["model"])
            _consume_assistant(session, message, timestamp, pending_tools)
        else:
            _consume_user(session, record, message, timestamp, pending_tools)

    session.title = title or _fallback_title(session)
    return session


def _consume_assistant(
    session: Session,
    message: dict[str, Any],
    timestamp,
    pending_tools: dict[str, ToolCall],
) -> None:
    content = message.get("content")
    text_parts: list[str] = []
    tool_calls: list[ToolCall] = []

    if isinstance(content, str):
        cleaned = strip_harness_noise(content)
        if cleaned:
            text_parts.append(cleaned)
    elif isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            if block_type == "text":
                cleaned = strip_harness_noise(str(block.get("text") or ""))
                if cleaned:
                    text_parts.append(cleaned)
            elif block_type == "thinking":
                continue
            elif block_type == "tool_use":
                call = ToolCall(
                    name=str(block.get("name") or "tool"),
                    call_id=str(block.get("id") or ""),
                    input_text=_stringify_input(block.get("input")),
                    summary=_summarize_tool(str(block.get("name") or "tool"), block.get("input")),
                )
                tool_calls.append(call)
                if call.call_id:
                    pending_tools[call.call_id] = call

    if not text_parts and not tool_calls:
        return
    session.turns.append(
        Turn(
            role="assistant",
            text="\n\n".join(text_parts),
            timestamp=timestamp,
            tool_calls=tool_calls,
        )
    )


def _consume_user(
    session: Session,
    record: dict[str, Any],
    message: dict[str, Any],
    timestamp,
    pending_tools: dict[str, ToolCall],
) -> None:
    if record.get("isMeta") is True:
        return

    content = message.get("content")
    tool_results: list[tuple[str, str, bool]] = []
    text_chunks: list[str] = []

    if isinstance(content, str):
        text_chunks.append(content)
    elif isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                if isinstance(block, str):
                    text_chunks.append(block)
                continue
            block_type = block.get("type")
            if block_type == "tool_result":
                tool_results.append(
                    (
                        str(block.get("tool_use_id") or ""),
                        _tool_result_text(block.get("content")),
                        bool(block.get("is_error")),
                    )
                )
            elif block_type == "text":
                text_chunks.append(str(block.get("text") or ""))
            elif block_type == "image":
                text_chunks.append("[image]")

    for call_id, output, is_error in tool_results:
        call = pending_tools.get(call_id)
        if call is not None:
            call.output = output
            call.is_error = is_error
        else:
            session.turns.append(
                Turn(
                    role="tool",
                    text="",
                    timestamp=timestamp,
                    tool_calls=[
                        ToolCall(
                            name="tool",
                            call_id=call_id,
                            output=output,
                            is_error=is_error,
                        )
                    ],
                    kind="tool_result",
                )
            )

    raw_text = "\n".join(chunk for chunk in text_chunks if chunk).strip()
    if not raw_text:
        return

    command = extract_slash_command(raw_text)
    if command:
        session.turns.append(
            Turn(role="user", text=command, timestamp=timestamp, kind="command")
        )
        return

    local_out = extract_local_command_output(raw_text)
    if local_out is not None:
        if local_out:
            session.turns.append(
                Turn(
                    role="system",
                    text=local_out,
                    timestamp=timestamp,
                    kind="note",
                )
            )
        return

    cleaned = strip_harness_noise(raw_text)
    if not cleaned:
        return
    if cleaned.startswith("[Request interrupted by"):
        session.turns.append(
            Turn(role="system", text=cleaned, timestamp=timestamp, kind="note")
        )
        return
    session.turns.append(Turn(role="user", text=cleaned, timestamp=timestamp))


def _tool_result_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return strip_harness_noise(content) or content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(str(block.get("text") or ""))
                elif block.get("type") == "image":
                    parts.append("[image]")
        return "\n".join(part for part in parts if part)
    return str(content)


def _stringify_input(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        return str(value)


def _summarize_tool(name: str, raw_input: Any) -> str:
    data = raw_input if isinstance(raw_input, dict) else {}
    if name == "Bash":
        command = str(data.get("command") or "").strip()
        return _clip(command, 120)
    if name in {"Read", "Write", "Edit"}:
        return str(data.get("file_path") or data.get("path") or "")
    if name == "NotebookEdit":
        return str(data.get("notebook_path") or "")
    if name in {"Grep", "Glob"}:
        pattern = str(data.get("pattern") or data.get("glob") or "")
        path = str(data.get("path") or "")
        return " ".join(part for part in (pattern, path) if part)
    if name == "WebFetch":
        return str(data.get("url") or "")
    if name == "WebSearch":
        return str(data.get("query") or "")
    if name == "Task":
        return _clip(str(data.get("description") or data.get("prompt") or ""), 80)
    if data:
        for key in ("file_path", "path", "command", "query", "pattern", "url"):
            if data.get(key):
                return _clip(str(data[key]), 120)
    return ""


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _project_from_cwd(cwd: str) -> str:
    name = Path(cwd).name.strip()
    return name or ""


def _project_from_path(path: Path) -> str:
    parent = path.parent.name
    if parent and parent not in {".", ""}:
        # Claude stores projects as slug dirs such as -home-dev-example-project
        slug = parent.lstrip("-").replace("-", "/")
        tail = Path(slug).name
        return tail or parent
    return "unknown-project"


def _fallback_title(session: Session) -> str:
    for turn in session.turns:
        if turn.role == "user" and turn.text:
            first = turn.text.strip().splitlines()[0]
            return _clip(first, 72)
    return session.session_id
