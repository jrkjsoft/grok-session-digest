"""Tests for timestamp parsing and timezone resolution."""

import unittest
from datetime import timedelta, timezone

from grok_session_digest.timeutil import (
    format_timestamp,
    parse_timestamp,
    resolve_timezone,
)


class TimeUtilTests(unittest.TestCase):
    def test_parse_iso_zulu(self) -> None:
        parsed = parse_timestamp("2026-03-15T02:22:01.000Z")
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.year, 2026)
        self.assertEqual(parsed.hour, 2)

    def test_utc_plus_8_formatting(self) -> None:
        parsed = parse_timestamp("2026-03-15T02:22:01.000Z")
        tz = resolve_timezone("UTC+8")
        self.assertEqual(tz, timezone(timedelta(hours=8), name="UTC+8"))
        self.assertEqual(format_timestamp(parsed, tz), "2026-03-15 10:22:01 UTC+8")

    def test_unknown_timezone(self) -> None:
        with self.assertRaises(ValueError):
            resolve_timezone("Not/AZone")


if __name__ == "__main__":
    unittest.main()
