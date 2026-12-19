"""Rule engine targeting common AI-generated code diff failure modes."""

from __future__ import annotations

import fnmatch
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from .diff import FileDiff

Severity = Literal["critical", "high", "medium", "low"]

_WEIGHTS: dict[Severity, int] = {
    "critical": 35,
    "high": 18,
    "medium": 8,
    "low": 3,
}

# Lazy placeholder comments frequently left by LLMs during edits.
_PLACEHOLDER_COMMENT_RE = re.compile(
    r"(?i)(?:#|//|/\*|<!--)\s*(?:"
    r"\.\.\.\s*(?:rest of|existing|remaining|unchanged|previous|code)|"
    r"rest of (?:the )?(?:code|file|function|implementation)|"
    r"existing (?:code|implementation) (?:unchanged|remains|here)|"
    r"keep existing (?:code|logic)|"
    r"your (?:code|logic|implementation) here|"
    r"implement (?:this|here|later)\b|"
    r"omitted for brevity"
    r")"
)

_TODO_RE = re.compile(r"(?:#|//|/\*)\s*\b(TODO|FIXME|HACK|XXX)\b")
_NOT_IMPL_RE = re.compile(r"\braise\s+NotImplementedError\b|\bthrow\s+new\s+Error\(['\"]Not implemented")

_TEST_SKIP_RE = re.compile(
    r"(?:"
    r"@pytest\.mark\.(?:skip|xfail)\b|"
    r"@unittest\.skip\b|"
    r"pytest\.skip\(|"
    r"\b(?:it|test|describe)\.skip\(|"
    r"\bt\.Skip\("
    r")"
)

_TRIVIAL_ASSERT_RE = re.compile(
    r"(?:"
    r"\bassert\s+True\b|"
    r"\bassertTrue\(\s*True\s*\)|"
    r"\bexpect\(\s*true\s*\)\.toBe\(\s*true\s*\)|"
    r"\bexpect\(\s*1\s*\)\.toBe\(\s*1\s*\)"
    r")"
)

_ASSERT_LINE_RE = re.compile(
    r"(?:\bassert\b|\bself\.assert|\bexpect\(|\bt\.Error|\bt\.Fatal|\brequire\.\w+|\bassert\.\w+)"
)

_TEST_FUNC_RE = re.compile(
    r"(?:^\s*(?:async\s+)?def\s+(test_[A-Za-z0-9_]+)\s*\(|"
    r"^\s*(?:it|test)\(\s*['\"]([^'\"]+)['\"])"
)

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("OpenAI API key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}\b")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b")),
)

_UNSAFE_PATTERNS: tuple[tuple[str, re.Pattern[str], Severity, str], ...] = (
    ("eval/exec call", re.compile(r"\b(?:eval|exec)\s*\("), "high", "Avoid dynamic code execution with eval/exec."),
    ("shell=True", re.compile(r"\bshell\s*=\s*True\b"), "high", "Pass an argv list to subprocess instead of shell=True."),
    ("verify=False", re.compile(r"\bverify\s*=\s*False\b"), "high", "Never disable TLS certificate verification."),
    ("chmod 777", re.compile(r"\bchmod\s+777\b"), "high", "Use least-privilege permissions instead of 777."),
    ("dangerouslySetInnerHTML", re.compile(r"\bdangerouslySetInnerHTML\b"), "medium", "Sanitize HTML or avoid raw HTML injection."),
)

_DEBUG_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("breakpoint()", re.compile(r"\bbreakpoint\s*\(")),
    ("pdb.set_trace()", re.compile(r"\bpdb\.set_trace\s*\(")),
    ("debugger statement", re.compile(r"^\s*debugger\s*;?\s*$")),
    ("console.log()", re.compile(r"\bconsole\.log\s*\(")),
)

_SWALLOWED_EXC_RE = re.compile(
    r"(?:"
    r"^\s*except\s*:\s*(?:#.*)?$|"
    r"^\s*except\s+(?:Base)?Exception(?:\s+as\s+\w+)?\s*:\s*pass\s*$|"
    r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}"
    r")"
)

_SUPPRESSION_RE = re.compile(
    r"(?:"
    r"#\s*type:\s*ignore\s*(?!\[)(?=$|#)|"
    r"#\s*noqa\s*(?!:)(?=$|#)|"
    r"//\s*@ts-(?:ignore|nocheck)\b|"
    r"//\s*eslint-disable(?:-next-line)?\s*(?=$|//)"
    r")"
)

RULE_DESCRIPTIONS: dict[str, str] = {
    "secret-leak": "Potential hardcoded API key or credential detected (always masked).",
    "placeholder-comment": "Lazy LLM truncation comment indicating dropped existing code.",
    "test-deleted": "Test function removed without a matching replacement.",
    "test-skipped": "Newly skipped or xfailed test weakening CI verification.",
    "trivially-true-assert": "Trivially true assertion weakening test coverage.",
    "unsafe-pattern": "Unsafe shortcut pattern such as eval/exec, shell=True, or verify=False.",
    "swallowed-exception": "Bare except or empty catch block silently swallowing errors.",
    "checker-suppression": "Blanket type-check or linter suppression comment added.",
    "assertion-removed": "Net drop in assertions inside a test file.",
    "stub-body": "Unimplemented NotImplementedError stub added.",
    "mass-deletion": "Large single-file deletion ratio.",
    "debug-leftover": "Debug breakpoint or console.log left in code.",
    "todo-added": "New TODO/FIXME/HACK marker introduced.",
}


@dataclass(frozen=True)
class Finding:
    """A single suspicious pattern found in a diff."""

    rule: str
    severity: Severity
    file: str
    line: int
    message: str
    snippet: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScanResult:
    """Aggregated result and AI Diff Risk Score."""

    files_scanned: int
    lines_added: int
    lines_removed: int
    findings: list[Finding] = field(default_factory=list)

    @property
    def risk_score(self) -> int:
        raw = sum(_WEIGHTS[f.severity] for f in self.findings)
        return min(100, raw)

    @property
    def risk_level(self) -> str:
        score = self.risk_score
        if score >= 70:
            return "CRITICAL"
        if score >= 40:
            return "HIGH"
        if score >= 15:
            return "MEDIUM"
        return "LOW"

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": {
                "files_scanned": self.files_scanned,
                "lines_added": self.lines_added,
                "lines_removed": self.lines_removed,
                "findings": len(self.findings),
                "risk_score": self.risk_score,
                "risk_level": self.risk_level,
            },
            "findings": [f.to_dict() for f in self.findings],
        }


def _mask_secret(token: str) -> str:
    if len(token) <= 8:
        return "*" * len(token)
    return f"{token[:4]}...{token[-3:]}"


def _truncate(text: str, limit: int = 88) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


def _is_ignored_path(path: str, patterns: list[str]) -> bool:
    normalized = path.replace("\\", "/")
    return any(fnmatch.fnmatch(normalized, pat) for pat in patterns)


def analyze_diffs(
    files: list[FileDiff],
    max_file_deletions: int = 120,
    ignore_rules: set[str] | None = None,
    ignore_paths: list[str] | None = None,
) -> ScanResult:
    """Run all slopguard rules across parsed FileDiff entries."""
    ignored = ignore_rules or set()
    ignored_paths = ignore_paths or []
    findings: list[Finding] = []
    total_added = 0
    total_removed = 0
    scanned_count = 0

    def add(finding: Finding) -> None:
        if finding.rule not in ignored:
            findings.append(finding)

    for fd in files:
        if ignored_paths and _is_ignored_path(fd.path, ignored_paths):
            continue
        scanned_count += 1
        total_added += len(fd.added)
        total_removed += len(fd.removed)

        # Skip scanning rules themselves when analyzing slopguard? No, keep honest.
        # 1. Per-added-line checks.
        for dl in fd.added:
            text = dl.content

            # Secrets (check all file types, including docs/config)
            for label, pat in _SECRET_PATTERNS:
                match = pat.search(text)
                if match and "example" not in text.lower() and "placeholder" not in text.lower():
                    masked = _mask_secret(match.group(0))
                    add(
                        Finding(
                            rule="secret-leak",
                            severity="critical",
                            file=fd.path,
                            line=dl.line_no,
                            message=f"Potential hardcoded {label} ({masked}).",
                            snippet="<redacted>",
                        )
                    )

            if not fd.is_code_file:
                continue

            if _PLACEHOLDER_COMMENT_RE.search(text):
                add(
                    Finding(
                        rule="placeholder-comment",
                        severity="high",
                        file=fd.path,
                        line=dl.line_no,
                        message="Placeholder comment detected — AI edit may have dropped existing code.",
                        snippet=_truncate(text),
                    )
                )

            if _NOT_IMPL_RE.search(text):
                add(
                    Finding(
                        rule="stub-body",
                        severity="medium",
                        file=fd.path,
                        line=dl.line_no,
                        message="Unimplemented stub added (`NotImplementedError`).",
                        snippet=_truncate(text),
                    )
                )

            if _TODO_RE.search(text):
                add(
                    Finding(
                        rule="todo-added",
                        severity="low",
                        file=fd.path,
                        line=dl.line_no,
                        message="New TODO/FIXME/HACK marker introduced.",
                        snippet=_truncate(text),
                    )
                )

            for label, pat, sev, advice in _UNSAFE_PATTERNS:
                if pat.search(text):
                    add(
                        Finding(
                            rule="unsafe-pattern",
                            severity=sev,
                            file=fd.path,
                            line=dl.line_no,
                            message=f"Unsafe pattern `{label}`: {advice}",
                            snippet=_truncate(text),
                        )
                    )

            for label, pat in _DEBUG_PATTERNS:
                if pat.search(text):
                    # Allow console.log only if it's obviously a CLI? Still flag as low.
                    add(
                        Finding(
                            rule="debug-leftover",
                            severity="low",
                            file=fd.path,
                            line=dl.line_no,
                            message=f"Debug leftover detected: {label}.",
                            snippet=_truncate(text),
                        )
                    )

            if _SWALLOWED_EXC_RE.search(text):
                add(
                    Finding(
                        rule="swallowed-exception",
                        severity="medium",
                        file=fd.path,
                        line=dl.line_no,
                        message="Bare `except:` or empty `catch {}` silently swallows errors.",
                        snippet=_truncate(text),
                    )
                )

            if _SUPPRESSION_RE.search(text):
                add(
                    Finding(
                        rule="checker-suppression",
                        severity="medium",
                        file=fd.path,
                        line=dl.line_no,
                        message="Blanket type/lint suppression added instead of fixing the root cause.",
                        snippet=_truncate(text),
                    )
                )

            if fd.is_test_file:
                if _TEST_SKIP_RE.search(text):
                    add(
                        Finding(
                            rule="test-skipped",
                            severity="high",
                            file=fd.path,
                            line=dl.line_no,
                            message="Newly skipped or xfailed test detected.",
                            snippet=_truncate(text),
                        )
                    )
                if _TRIVIAL_ASSERT_RE.search(text):
                    add(
                        Finding(
                            rule="trivially-true-assert",
                            severity="high",
                            file=fd.path,
                            line=dl.line_no,
                            message="Trivially true assertion weakens test coverage.",
                            snippet=_truncate(text),
                        )
                    )

        # 2. Test weakening / deleted tests.
        if fd.is_test_file and fd.is_code_file:
            removed_tests: dict[str, int] = {}
            added_tests: set[str] = set()
            for dl in fd.removed:
                m = _TEST_FUNC_RE.match(dl.content)
                if m:
                    name = m.group(1) or m.group(2)
                    removed_tests[name] = dl.line_no
            for dl in fd.added:
                m = _TEST_FUNC_RE.match(dl.content)
                if m:
                    name = m.group(1) or m.group(2)
                    added_tests.add(name)

            for name, line_no in sorted(removed_tests.items()):
                if name not in added_tests:
                    add(
                        Finding(
                            rule="test-deleted",
                            severity="high",
                            file=fd.path,
                            line=line_no,
                            message=f"Test `{name}` was removed without a matching replacement.",
                        )
                    )

            removed_asserts = sum(1 for dl in fd.removed if _ASSERT_LINE_RE.search(dl.content))
            added_asserts = sum(1 for dl in fd.added if _ASSERT_LINE_RE.search(dl.content))
            if removed_asserts > added_asserts:
                delta = removed_asserts - added_asserts
                add(
                    Finding(
                        rule="assertion-removed",
                        severity="medium",
                        file=fd.path,
                        line=fd.removed[0].line_no if fd.removed else 1,
                        message=f"Net loss of {delta} assertion(s) in test file ({removed_asserts} removed, {added_asserts} added).",
                    )
                )

        # 3. Massive deletion alert.
        if len(fd.removed) >= max_file_deletions and len(fd.removed) > len(fd.added) * 2:
            add(
                Finding(
                    rule="mass-deletion",
                    severity="medium",
                    file=fd.path,
                    line=1,
                    message=f"Large deletion detected: {len(fd.removed)} lines removed vs {len(fd.added)} added.",
                )
            )

    return ScanResult(
        files_scanned=scanned_count,
        lines_added=total_added,
        lines_removed=total_removed,
        findings=findings,
    )
