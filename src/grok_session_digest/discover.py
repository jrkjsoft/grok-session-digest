"""Discover Claude Code and Codex session files on disk."""

from __future__ import annotations

from pathlib import Path

from grok_session_digest.parsers.detect import detect_format

DEFAULT_CLAUDE_ROOT = Path.home() / ".claude" / "projects"
DEFAULT_CODEX_ROOT = Path.home() / ".codex" / "sessions"


def discover_session_files(
    input_path: Path | None = None,
    *,
    source: str = "all",
    claude_root: Path | None = None,
    codex_root: Path | None = None,
) -> list[Path]:
    """Return JSONL session paths from *input_path* or the default log dirs."""
    if input_path is not None:
        return _from_input(Path(input_path), source=source)

    files: list[Path] = []
    if source in {"all", "claude"}:
        files.extend(_claude_files(claude_root or DEFAULT_CLAUDE_ROOT))
    if source in {"all", "codex"}:
        files.extend(_codex_files(codex_root or DEFAULT_CODEX_ROOT))
    return _unique_sorted(files)


def discover_search_files(
    input_path: Path | None = None,
    *,
    source: str = "all",
) -> list[Path]:
    """Discover JSONL sessions and exported Markdown for ``search``."""
    if input_path is None:
        return discover_session_files(source=source)

    path = Path(input_path)
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise FileNotFoundError(f"Input path does not exist: {path}")

    files: list[Path] = []
    for candidate in path.rglob("*"):
        if not candidate.is_file():
            continue
        suffix = candidate.suffix.lower()
        if suffix == ".md":
            files.append(candidate)
        elif suffix == ".jsonl" and _wanted(candidate, source):
            files.append(candidate)
    return _unique_sorted(files)


def _from_input(path: Path, *, source: str) -> list[Path]:
    if path.is_file():
        if path.suffix.lower() in {".jsonl", ".md", ".json"}:
            return [path]
        raise ValueError(f"Unsupported input file: {path}")
    if not path.is_dir():
        raise FileNotFoundError(f"Input path does not exist: {path}")

    files: list[Path] = []
    for candidate in path.rglob("*.jsonl"):
        if candidate.is_file() and _wanted(candidate, source):
            files.append(candidate)
    return _unique_sorted(files)


def _wanted(path: Path, source: str) -> bool:
    if source == "all":
        return detect_format(path) in {"claude", "codex", None}
    detected = detect_format(path)
    return detected == source or detected is None


def _claude_files(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    files: list[Path] = []
    for project_dir in root.iterdir():
        if not project_dir.is_dir():
            continue
        files.extend(p for p in project_dir.glob("*.jsonl") if p.is_file())
        files.extend(p for p in project_dir.glob("*/subagents/**/*.jsonl") if p.is_file())
    return files


def _codex_files(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return [p for p in root.rglob("*.jsonl") if p.is_file()]


def _unique_sorted(files: list[Path]) -> list[Path]:
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in files:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        unique.append(path)
    unique.sort(key=lambda p: str(p))
    return unique
