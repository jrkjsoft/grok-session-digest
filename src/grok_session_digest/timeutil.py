"""Timestamp parsing and timezone localization."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - Python 3.10+ always has zoneinfo
    ZoneInfo = None  # type: ignore[misc, assignment]


UTC = timezone.utc
UTC_PLUS_8 = timezone(timedelta(hours=8), name="UTC+8")

_OFFSET_RE = re.compile(
    r"^(?:UTC)?\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?$",
    re.IGNORECASE,
)


def parse_timestamp(value: Any) -> datetime | None:
    """Parse ISO-8601, unix seconds, or unix milliseconds into aware UTC."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return _from_unix(float(value))
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"-?\d+(\.\d+)?", text):
        return _from_unix(float(text))
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        for fmt in (
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
        ):
            try:
                parsed = datetime.strptime(str(value).replace("Z", ""), fmt)
                break
            except ValueError:
                parsed = None  # type: ignore[assignment]
        if parsed is None:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _from_unix(value: float) -> datetime:
    # Values larger than year ~2286 in seconds are treated as milliseconds.
    if abs(value) > 1e11:
        value = value / 1000.0
    return datetime.fromtimestamp(value, tz=UTC)


def resolve_timezone(spec: str | None) -> tzinfo:
    """Resolve ``--tz``.

    ``None`` / ``local`` uses the machine timezone. ``UTC+8`` (and similar
    offsets) and IANA names such as ``Asia/Shanghai`` are also accepted.
    """
    if spec is None or spec.strip() == "" or spec.strip().lower() == "local":
        local = datetime.now().astimezone().tzinfo
        return local or UTC_PLUS_8

    raw = spec.strip()
    upper = raw.upper().replace(" ", "")
    if upper in {"UTC", "Z", "GMT"}:
        return UTC
    if upper in {"UTC+8", "UTC+08", "UTC+08:00", "+8", "+08", "+08:00"}:
        return UTC_PLUS_8

    match = _OFFSET_RE.fullmatch(raw.replace(" ", ""))
    if match:
        sign = 1 if match.group(1) == "+" else -1
        hours = int(match.group(2))
        minutes = int(match.group(3) or 0)
        return timezone(sign * timedelta(hours=hours, minutes=minutes), name=raw)

    if ZoneInfo is not None:
        try:
            return ZoneInfo(raw)
        except Exception as exc:  # noqa: BLE001 - invalid IANA names raise several types
            raise ValueError(f"Unknown timezone: {spec}") from exc
    raise ValueError(f"Unknown timezone: {spec}")


def format_timestamp(value: datetime | None, tz: tzinfo, *, with_seconds: bool = True) -> str:
    """Format an aware timestamp in ``tz`` for Markdown headings."""
    if value is None:
        return "unknown time"
    local = value.astimezone(tz)
    stamp = local.strftime("%Y-%m-%d %H:%M:%S" if with_seconds else "%Y-%m-%d %H:%M")
    label = _tz_label(tz, local)
    return f"{stamp} {label}".strip()


def _tz_label(tz: tzinfo, local: datetime) -> str:
    name = getattr(tz, "key", None) or tz.tzname(local) or ""
    if name:
        return name
    offset = local.utcoffset() or timedelta(0)
    total = int(offset.total_seconds())
    sign = "+" if total >= 0 else "-"
    total = abs(total)
    hours, rem = divmod(total, 3600)
    minutes = rem // 60
    if minutes:
        return f"UTC{sign}{hours:02d}:{minutes:02d}"
    return f"UTC{sign}{hours}"
