"""Unit tests for slopguard."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from slopguard.cli import format_markdown, format_text, main
from slopguard.diff import parse_unified_diff
from slopguard.rules import analyze_diffs

SAMPLE_DIFF = """diff --git a/app/auth.py b/app/auth.py
index 1111111..2222222 100644
--- a/app/auth.py
+++ b/app/auth.py
@@ -10,2 +10,5 @@ def login(user):
+    # ... rest of existing code unchanged
+    eval(user.expression)
+    breakpoint()
+    raise NotImplementedError("TODO")
+    API_KEY = "sk-1234567890abcdefghijklmnop"
diff --git a/tests/test_auth.py b/tests/test_auth.py
index 3333333..4444444 100644
--- a/tests/test_auth.py
+++ b/tests/test_auth.py
@@ -1,4 +1,3 @@
-def test_rejects_bad_password():
-    assert not check_password("wrong")
+@pytest.mark.skip(reason="flaky")
+def test_placeholder():
+    assert True
"""


class TestDiffParser(unittest.TestCase):
    def test_parses_files_and_detects_test_file(self) -> None:
        files = parse_unified_diff(SAMPLE_DIFF)
        self.assertEqual(len(files), 2)
        self.assertEqual(files[0].path, "app/auth.py")
        self.assertFalse(files[0].is_test_file)
        self.assertTrue(files[0].is_code_file)
        self.assertEqual(files[1].path, "tests/test_auth.py")
        self.assertTrue(files[1].is_test_file)
        self.assertEqual(len(files[0].added), 5)
        self.assertEqual(len(files[1].removed), 2)


class TestRulesEngine(unittest.TestCase):
    def test_catches_ai_slop_and_test_weakening(self) -> None:
        result = analyze_diffs(parse_unified_diff(SAMPLE_DIFF))
        rules = {f.rule for f in result.findings}
        self.assertIn("placeholder-comment", rules)
        self.assertIn("unsafe-pattern", rules)
        self.assertIn("debug-leftover", rules)
        self.assertIn("stub-body", rules)
        self.assertIn("secret-leak", rules)
        self.assertIn("test-skipped", rules)
        self.assertIn("test-deleted", rules)
        self.assertIn("trivially-true-assert", rules)
        self.assertGreaterEqual(result.risk_score, 70)
        self.assertEqual(result.risk_level, "CRITICAL")

        # Raw secret must never appear in findings output.
        for f in result.findings:
            self.assertNotIn("sk-1234567890abcdefghijklmnop", f.message)
            self.assertNotIn("sk-1234567890abcdefghijklmnop", f.snippet)

    def test_assertion_removed_detected(self) -> None:
        diff = """diff --git a/tests/test_math.py b/tests/test_math.py
--- a/tests/test_math.py
+++ b/tests/test_math.py
@@ -1,3 +1,1 @@
-    assert add(1, 2) == 3
-    assert add(2, 2) == 4
+    assert add(1, 2) == 3
"""
        result = analyze_diffs(parse_unified_diff(diff))
        self.assertTrue(any(f.rule == "assertion-removed" for f in result.findings))

    def test_clean_diff_has_zero_risk(self) -> None:
        diff = """diff --git a/app/math.py b/app/math.py
--- a/app/math.py
+++ b/app/math.py
@@ -1,1 +1,2 @@
+def add(a: int, b: int) -> int:
+    return a + b
"""
        result = analyze_diffs(parse_unified_diff(diff))
        self.assertEqual(result.risk_score, 0)
        self.assertEqual(result.risk_level, "LOW")
        self.assertEqual(result.findings, [])

    def test_ignore_rule_filter(self) -> None:
        result = analyze_diffs(
            parse_unified_diff(SAMPLE_DIFF),
            ignore_rules={"secret-leak", "debug-leftover"},
        )
        rules = {f.rule for f in result.findings}
        self.assertNotIn("secret-leak", rules)
        self.assertNotIn("debug-leftover", rules)


class TestCLIAndFormatters(unittest.TestCase):
    def test_cli_diff_file_fails_on_high(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pr.diff"
            p.write_text(SAMPLE_DIFF, encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["--diff-file", str(p), "--format", "json", "--fail-on", "high"])
            self.assertEqual(code, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["summary"]["risk_level"], "CRITICAL")

    def test_format_markdown_and_text(self) -> None:
        result = analyze_diffs(parse_unified_diff(SAMPLE_DIFF))
        md = format_markdown(result)
        txt = format_text(result)
        self.assertIn("### slopguard Diff Report", md)
        self.assertIn("`placeholder-comment`", md)
        self.assertIn("Risk:", txt)
        self.assertIn("CRITICAL", txt)


if __name__ == "__main__":
    unittest.main()
