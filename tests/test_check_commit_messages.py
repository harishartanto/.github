"""Unit tests for scripts/check_commit_messages.py."""

from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import check_commit_messages as checker  # noqa: E402


class CheckMessageTests(unittest.TestCase):
    def test_valid_simple_header(self) -> None:
        self.assertEqual(checker.check_message("abcdef12", "docs: add usage guide"), [])

    def test_valid_scoped_breaking_with_body_and_footers(self) -> None:
        msg = (
            "refactor(config)!: drop legacy v1 profile schema\n"
            "\n"
            "Supporting both versions required extra branching.\n"
            "\n"
            "BREAKING CHANGE: schema 1 is no longer accepted.\n"
            "Co-authored-by: Jane Doe <jane@example.com>\n"
            "Refs: 4a1b2c3\n"
        )
        self.assertEqual(checker.check_message("abcdef12", msg), [])

    def test_valid_revert_header(self) -> None:
        msg = (
            "revert: feat(parser): skip blank rows\n"
            "\n"
            "This reverts commit 1234567890abcdef.\n"
        )
        self.assertEqual(checker.check_message("abcdef12", msg), [])

    def test_rejects_unknown_type(self) -> None:
        violations = checker.check_message("abcdef12", "update: tweak settings")
        self.assertEqual([v.rule for v in violations], ["header-format"])

    def test_rejects_trailing_period(self) -> None:
        violations = checker.check_message("abcdef12", "fix: handle empty input.")
        self.assertEqual([v.rule for v in violations], ["header-period"])

    def test_rejects_header_over_72_chars(self) -> None:
        header = "feat(parser): " + "a" * 60
        violations = checker.check_message("abcdef12", header)
        self.assertEqual([v.rule for v in violations], ["header-length"])

    def test_rejects_missing_blank_line(self) -> None:
        msg = "fix: handle empty input\nNo blank line before body."
        violations = checker.check_message("abcdef12", msg)
        self.assertEqual([v.rule for v in violations], ["blank-line"])

    def test_rejects_forbidden_session_and_tracker_patterns(self) -> None:
        msg = (
            "fix: adjust parser\n"
            "\n"
            "Changed as agreed in https://linear.app/example/issue/HAR-12.\n"
        )
        violations = checker.check_message(
            "abcdef12", msg, issue_prefixes=("HAR",)
        )
        rules = {v.rule for v in violations}
        self.assertIn("session-phrase", rules)
        self.assertIn("tracker-link", rules)
        self.assertIn("issue-id", rules)

    def test_rejects_ai_attribution_but_allows_human_coauthor(self) -> None:
        ai_msg = (
            "feat: add script\n"
            "\n"
            "Co-authored-by: Claude <noreply@anthropic.com>\n"
        )
        violations = checker.check_message("abcdef12", ai_msg)
        self.assertEqual([v.rule for v in violations], ["ai-attribution"])

        url_msg = "feat: add script\n\nGenerated via https://claude.ai/code\n"
        violations_url = checker.check_message("abcdef12", url_msg)
        self.assertEqual([v.rule for v in violations_url], ["ai-attribution"])

    def test_stdin_cli_valid_and_invalid(self) -> None:
        with mock.patch.object(sys, "stdin", io.StringIO("feat: add validator\n")):
            self.assertEqual(checker.main(["--stdin"]), 0)

        with mock.patch.object(sys, "stdin", io.StringIO("   \n")):
            self.assertEqual(checker.main(["--stdin"]), 2)

        with mock.patch.object(sys, "stdin", io.StringIO("bad: invalid.\n")):
            self.assertEqual(checker.main(["--stdin"]), 1)


if __name__ == "__main__":
    unittest.main()
