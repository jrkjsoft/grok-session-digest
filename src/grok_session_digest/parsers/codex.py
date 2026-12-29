"""Parse OpenAI Codex CLI rollout ``.jsonl`` session files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from grok_session_digest.jsonl import iter_jsonl
from grok_session_digest.models import Session, ToolCall, Turn
from grok_session_digest.sanitize import strip_harness_noise
from grok_session_digest.timeutil import parse_timestamp

_SKIP_USER_PREFIXES = (
    "<environment_context>",
    "<recommended_plugins>",
    "<user_instructions>",
    "<skill>",
)


def parse_codex_session(path: Path) -> Session:
    session = Session(
        source="codex",
        session_id=path.stem,
        project=_project_from_path(path),
        source_path=path,
    )
    pending_tools: dict[str, ToolCall] = {}
    saw_response_messages = False

    records = list(iter_jsonl(path))
    for _, record in records:
        rec_type = record.get("type")
        payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
        timestamp = parse_timestamp(record.get("timestamp") or payload.get("timestamp"))
        if timestamp is not None:
            if session.started_at is None:
                session.started_at = timestamp
            session.ended_at = timestamp

        if rec_type == "session_meta":
            _apply_meta(session, payload or record)
            continue
        if rec_type == "turn_context":
            if payload.get("cwd") and not session.cwd:
                session.cwd = str(payload["cwd"])
                session.project = Path(session.cwd).name or session.project
            if payload.get("model"):
                session.model = str(payload["model"])
            continue
        if rec_type == "response_item":
            if _consume_response_item(session, payload, timestamp, pending_tools):
                saw_response_messages = True
            continue

    if not saw_response_messages:
        for _, record in records:
            if record.get("type") != "event_msg":
                continue
            payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
            timestamp = parse_timestamp(record.get("timestamp"))
            _consume_event_fallback(session, payload, timestamp)

    session.title = _fallback_title(session)
    return session


def _apply_meta(session: Session, payload: dict[str, Any]) -> None:
    session_id = payload.get("session_id") or payload.get("id")
    if session_id:
        session.session_id = str(session_id)
    cwd = payload.get("cwd")
    if cwd:
        session.cwd = str(cwd)
        session.project = Path(session.cwd).name or session.project
    git = payload.get("git")
    if isinstance(git, dict) and git.get("branch"):
        session.extra["git_branch"] = git["branch"]
    if payload.get("cli_version"):
        session.extra["cli_version"] = payload["cli_version"]
    started = parse_timestamp(payload.get("timestamp"))
    if started is not None and session.started_at is None:
        session.started_at = started


def _consume_response_item(
    session: Session,
    payload: dict[str, Any],
    timestamp,
    pending_tools: dict[str, ToolCall],
) -> bool:
    item_type = payload.get("type")
    # Older rollouts omit payload.type and put the message fields at the top.
    if item_type is None and payload.get("role"):
        item_type = "message"

    if item_type == "message":
        role = str(payload.get("role") or "")
        if role == "developer":
            return False
        text = _content_text(payload.get("content"))
        if not text and payload.get("message"):
            text = str(payload.get("message"))
        text = _clean_codex_user_text(text) if role == "user" else strip_harness_noise(text)
        if not text:
            return False
        mapped = "assistant" if role == "assistant" else "user"
        session.turns.append(Turn(role=mapped, text=text, timestamp=timestamp))
        return True

    if item_type in {"function_call", "custom_tool_call"}:
        name = str(payload.get("name") or "tool")
        call_id = str(payload.get("call_id") or payload.get("id") or "")
        raw_args = payload.get("arguments") if item_type == "function_call" else payload.get("input")
        input_text = _stringify(raw_args)
        call = ToolCall(
            name=name,
            call_id=call_id,
            input_text=input_text,
            summary=_summarize_codex_tool(name, raw_args),
        )
        if call_id:
            pending_tools[call_id] = call
        session.turns.append(
            Turn(role="assistant", text="", timestamp=timestamp, tool_calls=[call])
        )
        return False

    if item_type in {"function_call_output", "custom_tool_call_output"}:
        call_id = str(payload.get("call_id") or "")
        output = _output_text(payload.get("output"))
        call = pending_tools.get(call_id)
        if call is not None:
            call.output = output
        else:
            session.turns.append(
                Turn(
                    role="tool",
                    timestamp=timestamp,
                    tool_calls=[ToolCall(name="tool", call_id=call_id, output=output)],
                    kind="tool_result",
                )
            )
        return False

    if item_type == "reasoning":
        return False

    if item_type == "agent_message":
        text = _content_text(payload.get("content"))
        if text and not text.startswith("gAAAAA"):
            session.turns.append(
                Turn(role="assistant", text=text, timestamp=timestamp, kind="note")
            )
        return False

    # Older fallback: payload.message without a nested type.
    if payload.get("message") and not item_type:
        role = "assistant" if payload.get("type") == "agent_message" else "user"
        text = strip_harness_noise(str(payload.get("message")))
        if text:
            session.turns.append(Turn(role=role, text=text, timestamp=timestamp))
            return True
    return False


def _consume_event_fallback(session: Session, payload: dict[str, Any], timestamp) -> None:
    event_type = payload.get("type")
    if event_type == "user_message":
        text = _clean_codex_user_text(str(payload.get("message") or payload.get("text") or ""))
        if text:
            session.turns.append(Turn(role="user", text=text, timestamp=timestamp))
    elif event_type == "agent_message":
        text = strip_harness_noise(str(payload.get("message") or payload.get("text") or ""))
        if text:
            session.turns.append(Turn(role="assistant", text=text, timestamp=timestamp))
    elif event_type == "item_completed":
        item = payload.get("item") if isinstance(payload.get("item"), dict) else {}
        item_type = item.get("type")
        if item_type == "UserMessage":
            text = _clean_codex_user_text(_content_text(item.get("content")) or str(item.get("text") or ""))
            if text:
                session.turns.append(Turn(role="user", text=text, timestamp=timestamp))
        elif item_type == "AgentMessage":
            text = strip_harness_noise(_content_text(item.get("content")) or str(item.get("text") or ""))
            if text:
                session.turns.append(Turn(role="assistant", text=text, timestamp=timestamp))


def _content_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                block_type = block.get("type")
                if block_type in {"input_text", "output_text", "text", "summary_text"}:
                    parts.append(str(block.get("text") or ""))
        return "\n".join(part for part in parts if part)
    return str(content)


def _output_text(output: Any) -> str:
    if output is None:
        return ""
    if isinstance(output, str):
        return output
    return _content_text(output) or _stringify(output)


def _clean_codex_user_text(text: str) -> str:
    stripped = (text or "").lstrip()
    for prefix in _SKIP_USER_PREFIXES:
        if stripped.startswith(prefix) and strip_harness_noise(stripped) == "":
            return ""
    return strip_harness_noise(text)


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        parsed = _maybe_json(value)
        if parsed is not None and not isinstance(parsed, str):
            return json.dumps(parsed, ensure_ascii=False, indent=2)
        return value
    try:
        return json.dumps(value, ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        return str(value)


def _maybe_json(text: str) -> Any:
    stripped = text.strip()
    if not stripped or stripped[0] not in "{[":
        return None
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        return None


def _summarize_codex_tool(name: str, raw_args: Any) -> str:
    data: dict[str, Any] = {}
    if isinstance(raw_args, dict):
        data = raw_args
    elif isinstance(raw_args, str):
        parsed = _maybe_json(raw_args)
        if isinstance(parsed, dict):
            data = parsed
        else:
            return _clip(raw_args, 120)
    for key in ("command", "cmd", "path", "file_path", "pattern", "query"):
        if data.get(key):
            value = data[key]
            if isinstance(value, list):
                value = " ".join(str(part) for part in value)
            return _clip(str(value), 120)
    if name in {"exec", "shell", "shell_command", "exec_command"} and isinstance(raw_args, str):
        return _clip(raw_args, 120)
    return ""


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _project_from_path(path: Path) -> str:
    # ~/.codex/sessions/YYYY/MM/DD/rollout-....jsonl — date dirs are not projects.
    return "codex-session"


def _fallback_title(session: Session) -> str:
    for turn in session.turns:
        if turn.role == "user" and turn.text:
            first = turn.text.strip().splitlines()[0]
            return _clip(first, 72)
    return session.session_id
