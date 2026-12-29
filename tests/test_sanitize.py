"""Tests for harness-noise stripping."""

import unittest

from grok_session_digest.sanitize import (
    extract_local_command_output,
    extract_slash_command,
    is_harness_only,
    strip_harness_noise,
)


class SanitizeTests(unittest.TestCase):
    def test_strips_system_reminder(self) -> None:
        raw = (
            "<system-reminder>internal note</system-reminder>\n"
            "Please add a health check."
        )
        self.assertEqual(strip_harness_noise(raw), "Please add a health check.")

    def test_reconstructs_slash_command(self) -> None:
        raw = (
            "<command-name>/cost</command-name>\n"
            "<command-message>cost</command-message>\n"
            "<command-args>--verbose</command-args>"
        )
        self.assertEqual(extract_slash_command(raw), "/cost --verbose")

    def test_extracts_local_command_stdout(self) -> None:
        raw = "<local-command-stdout>Total cost: $0.04</local-command-stdout>"
        self.assertEqual(extract_local_command_output(raw), "Total cost: $0.04")

    def test_harness_only_reminder(self) -> None:
        self.assertTrue(is_harness_only("<system-reminder>only noise</system-reminder>"))
        self.assertFalse(is_harness_only("hello"))


if __name__ == "__main__":
    unittest.main()
