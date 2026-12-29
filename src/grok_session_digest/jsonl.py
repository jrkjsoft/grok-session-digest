"""JSONL helpers shared by parsers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator


def iter_jsonl(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    """Yield ``(line_number, object)`` pairs, skipping blank and torn lines."""
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line_no, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                yield line_no, value


def peek_objects(path: Path, limit: int = 12) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    for _, obj in iter_jsonl(path):
        objects.append(obj)
        if len(objects) >= limit:
            break
    return objects
