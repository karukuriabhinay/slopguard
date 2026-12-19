# slopguard

**Catch AI-generated code slop, weakened tests, placeholder stubs, and risky diffs before you merge.**

[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-blue)](#github-action)
[![Python](https://img.shields.io/badge/python-3.9%2B-3776ab)](#installation)
[![Zero Deps](https://img.shields.io/badge/dependencies-0-brightgreen)](#installation)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

AI coding agents (Codex, Claude Code, Cursor, Copilot) are fast—but they also silently introduce bugs normal linters miss:
- Replacing working code with `# ... rest of existing code unchanged`
- Deleting a failing test or slapping `@pytest.mark.skip` on it
- Replacing real checks with `assert True`
- Dropping `eval()`, `shell=True`, `verify=False`, or hardcoded API keys into a PR

**`slopguard`** inspects any `git diff` in milliseconds with **zero dependencies**, prints a **0–100 AI Diff Risk Score**, and blocks risky merges in pre-commit or GitHub Actions.

## Example Output

```text
slopguard v0.1.0  |  Risk: [############] 100/100 (CRITICAL)
Scanned 2 file(s) (+8 / -2 lines)

[HIGH] app/auth.py:10  (placeholder-comment)
       Placeholder comment detected — AI edit may have dropped existing code.
       | # ... rest of existing code unchanged
[HIGH] app/auth.py:11  (unsafe-pattern)
       Unsafe pattern `eval/exec call`: Avoid dynamic code execution with eval/exec.
       | eval(user.expression)
[CRIT] app/auth.py:14  (secret-leak)
       Potential hardcoded OpenAI API key (sk-1...nop).
       | <redacted>
[HIGH] tests/test_auth.py:10  (test-skipped)
       Newly skipped or xfailed test detected.
       | @pytest.mark.skip(reason="flaky")
[HIGH] tests/test_auth.py:1  (test-deleted)
       Test `test_rejects_bad_password` was removed without a matching replacement.
[HIGH] tests/test_auth.py:12  (trivially-true-assert)
       Trivially true assertion weakens test coverage.
       | assert True
```

## Installation

```bash
pip install .
```

Or run directly from source:

```bash
python -m slopguard --staged
```

## Usage

```bash
# Check staged changes before committing
slopguard --staged

# Check a feature branch against main (Markdown report for PR comments)
slopguard --base origin/main --format markdown

# Pipe any diff from stdin
git show HEAD | slopguard --stdin

# Fail CI on medium+ findings or risk score > 25
slopguard --base origin/main --fail-on medium --max-score 25

# Ignore specific rules
slopguard --staged --ignore debug-leftover,todo-added
```

## Built-in Rules

| Rule | Severity | What it catches |
|------|----------|-----------------|
| `secret-leak` | `critical` | Hardcoded API keys (`sk-`, `sk-ant-`, `ghp_`, `github_pat_`, `AKIA`, `AIza`, `xox*`) — always masked |
| `placeholder-comment` | `high` | Lazy LLM truncation comments (`# rest of existing code unchanged`, `omitted for brevity`) |
| `test-deleted` | `high` | Removed test functions (`def test_*`, `it(...)`, `test(...)`) with no replacement |
| `test-skipped` | `high` | Newly added `@pytest.mark.skip`, `xfail`, `@unittest.skip`, `it.skip(`, `t.Skip(` |
| `trivially-true-assert` | `high` | `assert True`, `assertTrue(True)`, `expect(true).toBe(true)` |
| `unsafe-pattern` | `high`/`medium` | `eval(`, `exec(`, `shell=True`, `verify=False`, `chmod 777`, `dangerouslySetInnerHTML` |
| `assertion-removed` | `medium` | Net drop in `assert` / `expect(` lines in a test file |
| `stub-body` | `medium` | Newly introduced `NotImplementedError` stubs |
| `mass-deletion` | `medium` | Large single-file deletion ratio |
| `debug-leftover` | `low` | `breakpoint()`, `pdb.set_trace()`, `debugger`, `console.log()` |
| `todo-added` | `low` | Newly introduced `TODO` / `FIXME` / `HACK` / `XXX` markers |

## GitHub Action

Drop this into `.github/workflows/slopguard.yml` on any repository:

```yaml
name: slopguard
on: [pull_request]

jobs:
  guard:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: karukuriabhinay/slopguard@v0.1.0
        with:
          base: origin/${{ github.base_ref }}
          fail-on: high
          format: markdown
```

## Roadmap

- [ ] `.slopguard.toml` config file for per-repo thresholds & custom regex rules
- [ ] Pre-commit hook manifest (`.pre-commit-hooks.yaml`)
- [ ] SARIF output for GitHub Code Scanning
- [ ] Detect hallucinated imports against `pyproject.toml` / `package.json`

## Development

```bash
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).
