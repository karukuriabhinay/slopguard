<p align="center">
  <img src="assets/banner.svg" alt="slopguard banner" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/karukuriabhinay/slopguard/actions/workflows/ci.yml"><img src="https://github.com/karukuriabhinay/slopguard/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/karukuriabhinay/slopguard/releases/latest"><img src="https://img.shields.io/github/v/release/karukuriabhinay/slopguard" alt="Latest release" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/python-3.9%2B-3776ab" alt="Python 3.9+" />
  <img src="https://img.shields.io/badge/dependencies-0-brightgreen" alt="Zero Dependencies" />
</p>

AI coding agents (**Codex, Claude Code, Cursor, Copilot**) move fast—but they also silently introduce regressions that normal linters miss:

- Replacing working code with `# ... rest of existing code unchanged`
- Deleting a failing test or slapping `@pytest.mark.skip` on it
- Weakening checks to `assert True` or silencing linters with `# type: ignore` / `// @ts-ignore`
- Swallowing failures with bare `except:` or empty `catch {}`
- Dropping `eval()`, `shell=True`, `verify=False`, or hardcoded API keys into a PR

**`slopguard`** scans any `git diff` in milliseconds with **zero external dependencies**, computes a **0–100 AI Diff Risk Score**, and blocks risky commits/PRs via CLI, **`pre-commit`**, **GitHub Actions**, or **SARIF 2.1.0** in GitHub Code Scanning.

## Example Output

```text
slopguard v0.2.0  |  Risk: [############] 100/100 (CRITICAL)
Scanned 2 file(s) (+10 / -2 lines)

[HIGH] app/auth.py:10  (placeholder-comment)
       Placeholder comment detected — AI edit may have dropped existing code.
       | # ... rest of existing code unchanged
[HIGH] app/auth.py:11  (unsafe-pattern)
       Unsafe pattern `eval/exec call`: Avoid dynamic code execution with eval/exec.
       | eval(user.expression)
[CRIT] app/auth.py:14  (secret-leak)
       Potential hardcoded OpenAI API key (sk-1...nop).
       | <redacted>
[MED ] app/auth.py:15  (swallowed-exception)
       Bare `except:` or empty `catch {}` silently swallows errors.
[MED ] app/auth.py:16  (checker-suppression)
       Blanket type/lint suppression added instead of fixing the root cause.
[HIGH] tests/test_auth.py:1  (test-skipped)
       Newly skipped or xfailed test detected.
[HIGH] tests/test_auth.py:1  (test-deleted)
       Test `test_rejects_bad_password` was removed without a matching replacement.
[HIGH] tests/test_auth.py:3  (trivially-true-assert)
       Trivially true assertion weakens test coverage.
```

## Quick Start

### Install from GitHub

```bash
pip install git+https://github.com/karukuriabhinay/slopguard.git
```

### Scaffold config + CI in one command

```bash
slopguard init
```

Creates `.slopguard.toml` and `.github/workflows/slopguard.yml` in your repo.

### Run locally

```bash
# Check staged changes before committing
slopguard --staged

# Compare your branch against main (Markdown table for PR comments)
slopguard --base origin/main --format markdown

# Export SARIF 2.1.0 for GitHub Code Scanning
slopguard --base origin/main --format sarif > slopguard.sarif

# Pipe any diff via stdin
git show HEAD | slopguard --stdin

# Fail CI on medium+ findings or risk score > 25
slopguard --base origin/main --fail-on medium --max-score 25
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
| `swallowed-exception` | `medium` | Bare `except:`, `except Exception: pass`, empty `catch {}` |
| `checker-suppression` | `medium` | Blanket `# type: ignore`, `# noqa`, `// @ts-ignore`, `// @ts-nocheck`, `// eslint-disable` |
| `assertion-removed` | `medium` | Net drop in `assert` / `expect(` lines in a test file |
| `stub-body` | `medium` | Newly introduced `NotImplementedError` stubs |
| `mass-deletion` | `medium` | Large single-file deletion ratio |
| `debug-leftover` | `low` | `breakpoint()`, `pdb.set_trace()`, `debugger`, `console.log()` |
| `todo-added` | `low` | Newly introduced `TODO` / `FIXME` / `HACK` / `XXX` markers |

## Configuration (`.slopguard.toml`)

```toml
fail_on = "high"
max_score = 40
max_file_deletions = 120
ignore_rules = ["todo-added"]
ignore_paths = ["*.lock", "*.min.js", "dist/*", "build/*"]
```

## pre-commit Integration

Add to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/karukuriabhinay/slopguard
    rev: v0.2.0
    hooks:
      - id: slopguard
```

## GitHub Action (PRs & Code Scanning)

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
      - uses: karukuriabhinay/slopguard@v0.2.0
        with:
          base: origin/${{ github.base_ref }}
          fail-on: high
          format: markdown
```

## Roadmap

- [x] `.slopguard.toml` config file with path globs (`v0.2.0`)
- [x] `pre-commit` hook manifest (`v0.2.0`)
- [x] SARIF 2.1.0 output for GitHub Code Scanning (`v0.2.0`)
- [x] `slopguard init` scaffolding command (`v0.2.0`)
- [ ] Publish to PyPI (`pip install slopguard`)
- [ ] AST-aware rules to further reduce false positives in Python/JS/TS
- [ ] Detect hallucinated imports against `pyproject.toml` / `package.json`

## Development

```bash
python -m unittest discover -s tests -v
```

Contributions are very welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).
