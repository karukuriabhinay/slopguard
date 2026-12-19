"""Unified diff parser and git diff loader."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field

_FILE_HEADER_RE = re.compile(r"^\+\+\+ b/(.+)$")
_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


@dataclass(frozen=True)
class DiffLine:
    """A single added or removed line in a unified diff."""

    line_no: int
    content: str


@dataclass
class FileDiff:
    """Parsed diff information for a single file."""

    path: str
    added: list[DiffLine] = field(default_factory=list)
    removed: list[DiffLine] = field(default_factory=list)

    @property
    def is_test_file(self) -> bool:
        lower = self.path.lower().replace("\\", "/")
        name = lower.rsplit("/", 1)[-1]
        return (
            "/tests/" in lower
            or "/test/" in lower
            or "/__tests__/" in lower
            or lower.startswith(("tests/", "test/", "__tests__/"))
            or name.startswith("test_")
            or name.endswith(("_test.py", "_test.go", ".test.js", ".test.ts", ".test.tsx", ".spec.js", ".spec.ts", ".spec.tsx"))
        )

    @property
    def is_code_file(self) -> bool:
        lower = self.path.lower()
        return lower.endswith(
            (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".rb", ".php", ".cs", ".c", ".cpp", ".h", ".sh")
        )


def parse_unified_diff(diff_text: str) -> list[FileDiff]:
    """Parse standard unified `git diff` output into FileDiff objects."""
    files: list[FileDiff] = []
    current: FileDiff | None = None
    old_line = 0
    new_line = 0

    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            current = None
            continue

        file_match = _FILE_HEADER_RE.match(raw)
        if file_match:
            current = FileDiff(path=file_match.group(1))
            files.append(current)
            continue

        if raw.startswith("+++ /dev/null"):
            # Deleted file; skip adding new-side header.
            continue

        hunk_match = _HUNK_HEADER_RE.match(raw)
        if hunk_match:
            old_line = int(hunk_match.group(1))
            new_line = int(hunk_match.group(2))
            continue

        if current is None:
            continue

        if raw.startswith("+") and not raw.startswith("+++"):
            content = raw[1:]
            if new_line == 1:
                content = content.lstrip("\ufeff")
            current.added.append(DiffLine(line_no=new_line, content=content))
            new_line += 1
        elif raw.startswith("-") and not raw.startswith("---"):
            content = raw[1:]
            if old_line == 1:
                content = content.lstrip("\ufeff")
            current.removed.append(DiffLine(line_no=old_line, content=content))
            old_line += 1
        elif raw.startswith(" "):
            old_line += 1
            new_line += 1

    return files


def load_git_diff(
    staged: bool = False,
    base: str = "",
    cwd: str | None = None,
) -> str:
    """Invoke `git diff` and return unified diff text."""
    cmd = ["git", "diff", "--no-color", "--unified=0"]
    if staged:
        cmd.append("--staged")
    elif base:
        cmd.append(f"{base}...HEAD")

    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"git diff failed (exit {proc.returncode}): {err}")
    return proc.stdout
