"""Command-line interface and output formatters for slopguard."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .diff import load_git_diff, parse_unified_diff
from .rules import ScanResult, analyze_diffs

_SEV_ORDER = {"low": 1, "medium": 2, "high": 3, "critical": 4}
_SEV_TAG = {
    "critical": "[CRIT]",
    "high": "[HIGH]",
    "medium": "[MED ]",
    "low": "[LOW ]",
}


def _risk_bar(score: int, width: int = 12) -> str:
    filled = round((score / 100) * width)
    return "#" * filled + "-" * (width - filled)


def format_text(result: ScanResult) -> str:
    lines: list[str] = [
        f"slopguard v{__version__}  |  Risk: [{_risk_bar(result.risk_score)}] {result.risk_score}/100 ({result.risk_level})",
        f"Scanned {result.files_scanned} file(s) (+{result.lines_added} / -{result.lines_removed} lines)",
        "",
    ]

    if not result.findings:
        lines.append("[ OK ] No AI slop, weakened tests, or risky patterns detected.")
        return "\n".join(lines)

    for f in result.findings:
        tag = _SEV_TAG.get(f.severity, f.severity.upper())
        lines.append(f"{tag} {f.file}:{f.line}  ({f.rule})")
        lines.append(f"       {f.message}")
        if f.snippet:
            lines.append(f"       | {f.snippet}")

    lines.append("")
    lines.append(f"Total findings: {len(result.findings)}")
    return "\n".join(lines)


def format_markdown(result: ScanResult) -> str:
    lines: list[str] = [
        "### slopguard Diff Report",
        "",
        f"**Risk Score:** `{result.risk_score}/100` (**{result.risk_level}**)  ",
        f"**Scope:** {result.files_scanned} file(s), `+{result.lines_added}` / `-{result.lines_removed}` lines",
        "",
    ]
    if not result.findings:
        lines.append("No suspicious AI slop, weakened tests, or risky patterns detected.")
        return "\n".join(lines)

    lines.append("| Severity | Rule | Location | Message |")
    lines.append("|----------|------|----------|---------|")
    for f in result.findings:
        msg = f.message.replace("|", "\\|")
        lines.append(f"| `{f.severity}` | `{f.rule}` | `{f.file}:{f.line}` | {msg} |")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="slopguard",
        description="Catch AI-generated code slop, weakened tests, placeholder stubs, and risky diffs before merging.",
    )
    parser.add_argument("--version", action="version", version=f"slopguard {__version__}")

    source = parser.add_mutually_exclusive_group()
    source.add_argument("--staged", action="store_true", help="Inspect staged changes (`git diff --staged`).")
    source.add_argument("--base", default="", help="Compare HEAD against a base ref (`git diff <base>...HEAD`).")
    source.add_argument("--diff-file", default="", help="Read a unified diff from a file path.")
    source.add_argument("--stdin", action="store_true", help="Read a unified diff from stdin.")

    parser.add_argument(
        "--format",
        choices=("text", "json", "markdown"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--fail-on",
        choices=("low", "medium", "high", "critical"),
        default="high",
        help="Exit with code 1 if any finding is at or above this severity (default: high).",
    )
    parser.add_argument(
        "--max-score",
        type=int,
        default=None,
        help="Exit with code 1 if the risk score exceeds this threshold (0-100).",
    )
    parser.add_argument(
        "--ignore",
        default="",
        help="Comma-separated list of rule IDs to ignore.",
    )
    parser.add_argument(
        "--max-file-deletions",
        type=int,
        default=120,
        help="Threshold for flagging mass deletions in a single file (default: 120).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.stdin:
            diff_text = sys.stdin.read()
        elif args.diff_file:
            diff_text = Path(args.diff_file).read_text(encoding="utf-8", errors="replace")
        else:
            diff_text = load_git_diff(staged=args.staged, base=args.base)
    except (OSError, RuntimeError) as exc:
        print(f"slopguard error: {exc}", file=sys.stderr)
        return 2

    files = parse_unified_diff(diff_text)
    ignored = {r.strip() for r in args.ignore.split(",") if r.strip()}
    result = analyze_diffs(
        files,
        max_file_deletions=args.max_file_deletions,
        ignore_rules=ignored,
    )

    if args.format == "json":
        print(json.dumps(result.to_dict(), indent=2))
    elif args.format == "markdown":
        print(format_markdown(result))
    else:
        print(format_text(result))

    threshold = _SEV_ORDER[args.fail_on]
    should_fail = any(_SEV_ORDER[f.severity] >= threshold for f in result.findings)
    if args.max_score is not None and result.risk_score > args.max_score:
        should_fail = True
    return 1 if should_fail else 0


if __name__ == "__main__":
    sys.exit(main())
