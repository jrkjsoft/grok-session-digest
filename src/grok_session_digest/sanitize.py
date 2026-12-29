"""Strip harness XML noise and reconstruct slash-command prompts."""

from __future__ import annotations

import re

# Tags Claude Code and Codex inject into user/assistant text.
HARNESS_TAGS = (
    "system-reminder",
    "command-name",
    "command-message",
    "command-args",
    "local-command-stdout",
    "local-command-stderr",
    "local-command-caveat",
    "ide_opened_file",
    "ide_selection",
    "task-notification",
    "side-sessions-event",
    "ci-monitor-event",
    "create-pr-command",
    "environment_context",
    "recommended_plugins",
    "skill",
    "guardian_tool_descriptions",
    "turn_aborted",
    "subagent_notification",
    "user_instructions",
)

_TAG_ALT = "|".join(re.escape(tag) for tag in HARNESS_TAGS)
_BLOCK_RE = re.compile(
    rf"<({_TAG_ALT})(?:\s[^>]*)?>.*?</\1>",
    re.DOTALL | re.IGNORECASE,
)
_COMMAND_NAME_RE = re.compile(
    r"<command-name>\s*(.*?)\s*</command-name>",
    re.DOTALL | re.IGNORECASE,
)
_COMMAND_ARGS_RE = re.compile(
    r"<command-args>\s*(.*?)\s*</command-args>",
    re.DOTALL | re.IGNORECASE,
)
_LOCAL_STDOUT_RE = re.compile(
    r"<local-command-stdout>\s*(.*?)\s*</local-command-stdout>",
    re.DOTALL | re.IGNORECASE,
)
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_MULTI_BLANK_RE = re.compile(r"\n{3,}")


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def extract_slash_command(text: str) -> str | None:
    """If *text* is only slash-command wrappers, return ``/name args``."""
    if not text or "<command-name>" not in text.lower():
        return None
    remainder = _BLOCK_RE.sub("", text).strip()
    if remainder:
        return None
    name_match = _COMMAND_NAME_RE.search(text)
    if not name_match:
        return None
    name = name_match.group(1).strip()
    if not name:
        return None
    if not name.startswith("/"):
        name = "/" + name
    args_match = _COMMAND_ARGS_RE.search(text)
    args = args_match.group(1).strip() if args_match else ""
    return f"{name} {args}".strip()


def extract_local_command_output(text: str) -> str | None:
    match = _LOCAL_STDOUT_RE.search(text or "")
    if not match:
        return None
    remainder = _BLOCK_RE.sub("", text).strip()
    if remainder:
        return None
    return strip_ansi(match.group(1)).strip()


def strip_harness_noise(text: str) -> str:
    """Remove known harness tags and collapse leftover whitespace."""
    if not text:
        return ""
    cleaned = strip_ansi(text)
    cleaned = _BLOCK_RE.sub("", cleaned)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _MULTI_BLANK_RE.sub("\n\n", cleaned)
    return cleaned.strip()


def is_harness_only(text: str) -> bool:
    """True when stripping noise leaves nothing a human typed."""
    if extract_slash_command(text):
        return False
    if extract_local_command_output(text) is not None:
        return False
    return strip_harness_noise(text) == ""
