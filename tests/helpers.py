"""Shared paths for unit tests."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
CLAUDE_FIXTURE = (
    EXAMPLES
    / "claude"
    / "-home-dev-example-todo-api"
    / "7c9e6679-7425-40de-944b-e07fc1f90ae7.jsonl"
)
CODEX_FIXTURE = (
    EXAMPLES
    / "codex"
    / "2026"
    / "03"
    / "15"
    / "rollout-2026-03-15T10-22-00-9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d.jsonl"
)
