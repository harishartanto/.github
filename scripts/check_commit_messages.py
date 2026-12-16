#!/usr/bin/env python3
"""Commit message validator for the harishartanto Conventional Commits baseline.

Checks mechanical rules from CONTRIBUTING.md:
- Conventional Commits v1.0.0 header format (<type>[optional (<scope>)][optional !]: <summary>)
- Maximum header length (default: 72 characters)
- No trailing period in the summary
- Blank line separating header and body
- Forbidden external/session patterns and AI tool attributions

Merge commits are skipped in git range checks (--no-merges).

Usage:
    python3 scripts/check_commit_messages.py [range]
    python3 scripts/check_commit_messages.py --push <before> <after>
    python3 scripts/check_commit_messages.py --stdin
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

DEFAULT_RANGE = "origin/main..HEAD"
DEFAULT_MAX_LENGTH = 72
ZERO_SHA = "0" * 40

DEFAULT_TYPES: tuple[str, ...] = (
    "feat",
    "fix",
    "refactor",
    "perf",
    "style",
    "docs",
    "test",
    "build",
    "ci",
    "chore",
    "revert",
)

HEADER_RE = re.compile(
    r"^(?P<type>[a-z]+)(?:\((?P<scope>[a-zA-Z0-9._/-]+)\))?(?P<breaking>!)?:\s(?P<summary>\S.*)$"
)

BASE_FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("tracker-link", re.compile(r"linear\.app", re.I)),
    ("session-phrase", re.compile(r"\bas agreed\b", re.I)),
    ("session-phrase", re.compile(r"\bper review\b", re.I)),
    ("session-phrase", re.compile(r"\bthe reviewer\b", re.I)),
    ("session-phrase", re.compile(r"\bthe decision doc\b", re.I)),
    ("session-phrase", re.compile(r"\b(?i:option) (?:[A-Z]|\d+)\b")),
    ("session-phrase", re.compile(r"\b(?i:plan) [A-Z]\b")),
    ("ai-attribution", re.compile(r"claude\.ai/code|claude\.com/claude-code", re.I)),
    (
        "ai-attribution",
        re.compile(
            r"^\s*Co-authored-by:.*\b(claude|anthropic|openai|chatgpt|codex|copilot|gemini|antigravity|cursor|windsurf|aider)\b",
            re.I,
        ),
    ),
)

SNIPPET_RADIUS = 30


@dataclass(frozen=True)
class Violation:
    sha: str
    rule: str
    snippet: str

    def __str__(self) -> str:
        return f"{self.sha}: [{self.rule}] {self.snippet}"


def snippet(text: str, start: int, end: int) -> str:
    left = max(0, start - SNIPPET_RADIUS)
    right = min(len(text), end + SNIPPET_RADIUS)
    body = " ".join(text[left:right].split())
    return ("..." if left else "") + body + ("..." if right < len(text) else "")


def build_forbidden_patterns(
    issue_prefixes: Sequence[str] = (),
) -> tuple[tuple[str, re.Pattern[str]], ...]:
    patterns = list(BASE_FORBIDDEN_PATTERNS)
    for prefix in issue_prefixes:
        cleaned = prefix.strip()
        if cleaned:
            patterns.append(
                ("issue-id", re.compile(rf"\b{re.escape(cleaned)}-\d+\b", re.I))
            )
    return tuple(patterns)


def check_header(
    header: str,
    allowed_types: Sequence[str] = DEFAULT_TYPES,
    max_length: int = DEFAULT_MAX_LENGTH,
) -> Iterator[tuple[str, str]]:
    if len(header) > max_length:
        yield "header-length", f"{len(header)} > {max_length}: {header}"
    match = HEADER_RE.match(header)
    if match is None or match["type"] not in allowed_types:
        yield "header-format", header
        return
    if match["summary"].rstrip().endswith("."):
        yield "header-period", header


def check_message(
    sha: str,
    message: str,
    allowed_types: Sequence[str] = DEFAULT_TYPES,
    max_length: int = DEFAULT_MAX_LENGTH,
    issue_prefixes: Sequence[str] = (),
) -> list[Violation]:
    short = sha[:8]
    normalized = message.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.strip("\n").split("\n")
    violations = [
        Violation(short, rule, text)
        for rule, text in check_header(lines[0], allowed_types, max_length)
    ]
    if len(lines) > 1 and lines[1].strip():
        violations.append(Violation(short, "blank-line", lines[1]))
    patterns = build_forbidden_patterns(issue_prefixes)
    for line in lines:
        for rule, pattern in patterns:
            for match in pattern.finditer(line):
                violations.append(Violation(short, rule, snippet(line, *match.span())))
    return violations


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], capture_output=True, text=True, encoding="utf-8"
    )
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def git_ok(*args: str) -> bool:
    result = subprocess.run(["git", *args], capture_output=True, text=True)
    return result.returncode == 0


def push_range(before: str, after: str) -> tuple[str, str | None]:
    fallback = f"{after}^!"
    if before == ZERO_SHA:
        reason = "before SHA is all zeros (new branch)"
    elif git_ok("fetch", "-q", "origin", before) and git_ok(
        "cat-file", "-e", f"{before}^{{commit}}"
    ):
        return f"{before}..{after}", None
    else:
        reason = f"before commit {before[:8]} could not be fetched"
    return fallback, (
        f"warning: full range unavailable ({reason}); checking {fallback} only"
    )


def commits(revision_range: str) -> list[tuple[str, str]]:
    log = git("log", "--no-merges", "--format=%H%x00%B%x1e", revision_range, "--")
    entries: list[tuple[str, str]] = []
    for record in log.split("\x1e"):
        record = record.lstrip("\n")
        if record:
            sha, message = record.split("\x00", 1)
            entries.append((sha, message))
    return entries


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate commit messages against Conventional Commits rules."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--stdin",
        action="store_true",
        help="Validate a single candidate commit message from stdin.",
    )
    mode.add_argument(
        "--push",
        nargs=2,
        metavar=("BEFORE", "AFTER"),
        help="Validate commits in a push range (BEFORE..AFTER).",
    )
    parser.add_argument(
        "range",
        nargs="?",
        help=f"Git revision range to check (default: {DEFAULT_RANGE}).",
    )
    parser.add_argument(
        "--types",
        default=",".join(DEFAULT_TYPES),
        help="Comma-separated list of allowed commit types.",
    )
    parser.add_argument(
        "--max-length",
        type=int,
        default=DEFAULT_MAX_LENGTH,
        help=f"Maximum header length in characters (default: {DEFAULT_MAX_LENGTH}).",
    )
    parser.add_argument(
        "--forbid-issue-prefix",
        action="append",
        default=[],
        help="Forbid private issue IDs matching <PREFIX>-<digits> (repeatable).",
    )
    args = parser.parse_args(argv)
    if (args.stdin or args.push) and args.range:
        parser.error("cannot combine a positional range with --stdin or --push")
    if args.max_length < 1:
        parser.error("--max-length must be positive")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    allowed_types = tuple(t.strip() for t in args.types.split(",") if t.strip())
    if not allowed_types:
        print("no allowed commit types specified", file=sys.stderr)
        return 2

    if args.stdin:
        message = sys.stdin.read()
        if not message.strip():
            print("commit message from stdin is empty", file=sys.stderr)
            return 2
        print("checking candidate commit message (stdin)", file=sys.stderr)
        violations = check_message(
            "stdin",
            message,
            allowed_types=allowed_types,
            max_length=args.max_length,
            issue_prefixes=args.forbid_issue_prefix,
        )
        for violation in violations:
            print(violation)
        return 1 if violations else 0

    if args.push:
        revision_range, warning = push_range(args.push[0], args.push[1])
        if warning:
            print(warning, file=sys.stderr)
    else:
        revision_range = args.range or DEFAULT_RANGE

    try:
        entries = commits(revision_range)
    except SystemExit as error:
        print(error, file=sys.stderr)
        return 2

    print(f"checking {revision_range}: {len(entries)} commit(s)", file=sys.stderr)
    violations = [
        v
        for sha, message in entries
        for v in check_message(
            sha,
            message,
            allowed_types=allowed_types,
            max_length=args.max_length,
            issue_prefixes=args.forbid_issue_prefix,
        )
    ]
    for violation in violations:
        print(violation)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
