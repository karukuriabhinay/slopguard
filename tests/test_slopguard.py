"""Unit tests for slopguard."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from slopguard.cli import format_markdown, format_text, main
from slopguard.config import _parse_minimal_toml, load_config
from slopguard.diff import parse_unified_diff
from slopguard.rules import analyze_diffs
from slopguard.sarif import format_sarif

SAMPLE_DIFF = """diff --git a/app/auth.py b/app/auth.py
index 1111111..2222222 100644
--- a/app/auth.py
+++ b/app/auth.py
@@ -10,2 +10,7 @@ def login(user):
+    # ... rest of existing code unchanged
+    eval(user.expression)
+    breakpoint()
+    raise NotImplementedError("TODO")
+    API_KEY = "sk-1234567890abcdefghijklmnop"
+    except Exception: pass
+    x = foo()  # type: ignore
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
        self.assertEqual(len(files[0].added), 7)
        self.assertEqual(len(files[1].removed), 2)

    def test_strips_utf8_bom_on_line_one(self) -> None:
        diff = (
            "diff --git a/test_bom.py b/test_bom.py\n"
            "--- a/test_bom.py\n"
            "+++ b/test_bom.py\n"
            "@@ -1,2 +1,1 @@\n"
            "-\ufeffdef test_auth():\n"
            "-    assert True\n"
            "+# removed\n"
        )
        result = analyze_diffs(parse_unified_diff(diff))
        self.assertTrue(any(f.rule == "test-deleted" and "test_auth" in f.message for f in result.findings))


class TestRulesEngine(unittest.TestCase):
    def test_catches_ai_slop_and_test_weakening(self) -> None:
        result = analyze_diffs(parse_unified_diff(SAMPLE_DIFF))
        rules = {f.rule for f in result.findings}
        self.assertIn("placeholder-comment", rules)
        self.assertIn("unsafe-pattern", rules)
        self.assertIn("debug-leftover", rules)
        self.assertIn("stub-body", rules)
        self.assertIn("secret-leak", rules)
        self.assertIn("swallowed-exception", rules)
        self.assertIn("checker-suppression", rules)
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

    def test_targeted_type_ignore_not_flagged(self) -> None:
        diff = """diff --git a/app/compat.py b/app/compat.py
--- a/app/compat.py
+++ b/app/compat.py
@@ -1,1 +1,2 @@
+import tomllib  # type: ignore[import-not-found]
+x = foo()  # noqa: F401
"""
        result = analyze_diffs(parse_unified_diff(diff))
        self.assertEqual(result.findings, [])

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

    def test_ignore_rule_and_path_filters(self) -> None:
        result = analyze_diffs(
            parse_unified_diff(SAMPLE_DIFF),
            ignore_rules={"secret-leak", "debug-leftover"},
            ignore_paths=["tests/*"],
        )
        rules = {f.rule for f in result.findings}
        self.assertNotIn("secret-leak", rules)
        self.assertNotIn("debug-leftover", rules)
        self.assertNotIn("test-deleted", rules)
        self.assertEqual(result.files_scanned, 1)


class TestConfigAndSarif(unittest.TestCase):
    def test_load_toml_config_and_minimal_fallback(self) -> None:
        toml_text = (
            'fail_on = "medium"\n'
            "max_score = 30\n"
            "max_file_deletions = 80\n"
            'ignore_rules = ["todo-added", "debug-leftover"]\n'
            'ignore_paths = ["dist/*", "*.min.js"]\n'
        )
        parsed = _parse_minimal_toml(toml_text)
        self.assertEqual(parsed["fail_on"], "medium")
        self.assertEqual(parsed["max_score"], 30)
        self.assertEqual(parsed["ignore_rules"], ["todo-added", "debug-leftover"])

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / ".slopguard.toml"
            cfg_path.write_text(toml_text, encoding="utf-8")
            cfg = load_config(cfg_path)
            self.assertEqual(cfg.fail_on, "medium")
            self.assertEqual(cfg.max_score, 30)
            self.assertEqual(cfg.max_file_deletions, 80)
            self.assertEqual(cfg.ignore_rules, {"todo-added", "debug-leftover"})
            self.assertEqual(cfg.ignore_paths, ["dist/*", "*.min.js"])

    def test_sarif_output_structure(self) -> None:
        result = analyze_diffs(parse_unified_diff(SAMPLE_DIFF))
        sarif = format_sarif(result)
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(len(sarif["runs"]), 1)
        run = sarif["runs"][0]
        self.assertEqual(run["tool"]["driver"]["name"], "slopguard")
        self.assertEqual(len(run["results"]), len(result.findings))
        # Ensure raw secret never leaks into SARIF.
        self.assertNotIn("sk-1234567890abcdefghijklmnop", json.dumps(sarif))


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

    def test_cli_sarif_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pr.diff"
            p.write_text(SAMPLE_DIFF, encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["--diff-file", str(p), "--format", "sarif"])
            self.assertEqual(code, 1)
            sarif = json.loads(buf.getvalue())
            self.assertEqual(sarif["version"], "2.1.0")

    def test_cli_init_scaffolds_and_respects_existing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["init", "--dir", tmp])
            self.assertEqual(code, 0)
            self.assertTrue((Path(tmp) / ".slopguard.toml").exists())
            self.assertTrue((Path(tmp) / ".github" / "workflows" / "slopguard.yml").exists())
            # Running again without --force skips existing files.
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                code2 = main(["init", "--dir", tmp])
            self.assertEqual(code2, 0)
            self.assertIn("[SKIP]", buf2.getvalue())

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
