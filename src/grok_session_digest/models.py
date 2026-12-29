"""Shared data models for parsed coding-assistant sessions."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class ToolCall:
    """A single tool invocation and its (optional) result."""

    name: str
    call_id: str = ""
    summary: str = ""
    input_text: str = ""
    output: str = ""
    is_error: bool = False


@dataclass
class Turn:
    """One conversational turn after noise has been stripped."""

    role: str
    text: str = ""
    timestamp: datetime | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    kind: str = "message"  # message | command | tool_result | note


@dataclass
class Session:
    """A normalized session reconstructed from a JSONL log."""

    source: str  # claude | codex | markdown
    session_id: str
    project: str
    source_path: Path
    title: str = ""
    cwd: str = ""
    started_at: datetime | None = None
    ended_at: datetime | None = None
    model: str = ""
    turns: list[Turn] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def date_key(self) -> str:
        if self.started_at is not None:
            return self.started_at.strftime("%Y-%m-%d")
        return "unknown-date"

    def transcript_text(self) -> str:
        parts: list[str] = []
        for turn in self.turns:
            header = turn.role
            if turn.text:
                parts.append(f"{header}: {turn.text}")
            for call in turn.tool_calls:
                line = f"tool {call.name}"
                if call.summary:
                    line += f" {call.summary}"
                parts.append(line)
                if call.output:
                    parts.append(call.output)
        return "\n".join(parts)
