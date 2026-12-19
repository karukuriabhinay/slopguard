"""Command-line interface and output formatters for slopguard."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .config import DEFAULT_CONFIG_NAME, load_config
from .diff import load_git_diff, parse_unified_diff
from .rules import ScanResult, analyze_diffs
from .sarif import format_sarif

_SEV_ORDER = {"low": 1, "medium": 2, "high": 3, "critical": 4}
_SEV_TAG = {
    "critical": "[CRIT]",
    "high": "[HIGH]",
    "medium": "[MED ]",
    "low": "[LOW ]",
}

_DEFAULT_TOML_TEMPLATE = """# slopguard configuration
# Docs: https://github.com/karukuriabhinay/slopguard

fail_on = "high"
# max_score = 40
max_file_deletions = 120
ignore_rules = []
ignore_paths = [
  "*.lock",
  "*.min.js",
  "dist/*",
  "build/*",
]
"""

_DEFAULT_WORKFLOW_TEMPLATE = """name: slopguard

on:
  pull_request:

jobs:
  guard:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: karukuriabhinay/slopguard@v0.2.0
        with:
          base: origin/${{ github.base_ref }}
          fail-on: high
          format: markdown
"""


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


def _run_init(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="slopguard init",
        description="Scaffold `.slopguard.toml` and a GitHub Actions workflow in the current repo.",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite existing files.")
    parser.add_argument("--no-workflow", action="store_true", help="Only create `.slopguard.toml`.")
    parser.add_argument("--dir", default=".", help="Target directory (default: current directory).")
    args = parser.parse_args(argv)

    root = Path(args.dir)
    targets: list[tuple[Path, str]] = [(root / DEFAULT_CONFIG_NAME, _DEFAULT_TOML_TEMPLATE)]
    if not args.no_workflow:
        targets.append((root / ".github" / "workflows" / "slopguard.yml", _DEFAULT_WORKFLOW_TEMPLATE))

    for target, content in targets:
        if target.exists() and not args.force:
            print(f"[SKIP] {target} already exists (use --force to overwrite).")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        print(f"[ OK ] Created {target}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="slopguard",
        description=(
            "Catch AI-generated code slop, weakened tests, placeholder stubs, and risky diffs before merging. "
            "Run `slopguard init` to scaffold config and CI."
        ),
    )
    parser.add_argument("--version", action="version", version=f"slopguard {__version__}")

    source = parser.add_mutually_exclusive_group()
    source.add_argument("--staged", action="store_true", help="Inspect staged changes (`git diff --staged`).")
    source.add_argument("--base", default="", help="Compare HEAD against a base ref (`git diff <base>...HEAD`).")
    source.add_argument("--diff-file", default="", help="Read a unified diff from a file path.")
    source.add_argument("--stdin", action="store_true", help="Read a unified diff from stdin.")

    parser.add_argument(
        "--format",
        choices=("text", "json", "markdown", "sarif"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--config",
        default="",
        help=f"Path to config file (auto-loads `{DEFAULT_CONFIG_NAME}` if present).",
    )
    parser.add_argument(
        "--fail-on",
        choices=("low", "medium", "high", "critical"),
        default=None,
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
        help="Comma-separated list of rule IDs to ignore (merged with config).",
    )
    parser.add_argument(
        "--ignore-paths",
        default="",
        help="Comma-separated glob patterns of file paths to skip (merged with config).",
    )
    parser.add_argument(
        "--max-file-deletions",
        type=int,
        default=None,
        help="Threshold for flagging mass deletions in a single file (default: 120).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0] == "init":
        return _run_init(raw_argv[1:])

    parser = build_parser()
    args = parser.parse_args(raw_argv)

    try:
        cfg_path = Path(args.config) if args.config else None
        cfg = load_config(cfg_path)
    except (OSError, ValueError) as exc:
        print(f"slopguard config error: {exc}", file=sys.stderr)
        return 2

    fail_on = args.fail_on if args.fail_on is not None else cfg.fail_on
    max_score = args.max_score if args.max_score is not None else cfg.max_score
    max_deletions = args.max_file_deletions if args.max_file_deletions is not None else cfg.max_file_deletions
    ignored_rules = set(cfg.ignore_rules) | {r.strip() for r in args.ignore.split(",") if r.strip()}
    ignored_paths = list(cfg.ignore_paths) + [
        p.strip().replace("\\", "/") for p in args.ignore_paths.split(",") if p.strip()
    ]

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
    result = analyze_diffs(
        files,
        max_file_deletions=max_deletions,
        ignore_rules=ignored_rules,
        ignore_paths=ignored_paths,
    )

    if args.format == "json":
        print(json.dumps(result.to_dict(), indent=2))
    elif args.format == "sarif":
        print(json.dumps(format_sarif(result), indent=2))
    elif args.format == "markdown":
        print(format_markdown(result))
    else:
        print(format_text(result))

    threshold = _SEV_ORDER[fail_on]
    should_fail = any(_SEV_ORDER[f.severity] >= threshold for f in result.findings)
    if max_score is not None and result.risk_score > max_score:
        should_fail = True
    return 1 if should_fail else 0


if __name__ == "__main__":
    sys.exit(main())
