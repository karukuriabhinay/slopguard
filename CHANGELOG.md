# Changelog

## [0.2.0] - 2026-12-19

### Added
- `.slopguard.toml` configuration support (zero-dependency `tomllib` + Python 3.9/3.10 fallback) including `ignore_paths` glob matching.
- `--format sarif` exporting valid **SARIF 2.1.0** for GitHub Code Scanning.
- `slopguard init` command to scaffold `.slopguard.toml` and `.github/workflows/slopguard.yml`.
- `.pre-commit-hooks.yaml` for drop-in `pre-commit` integration.
- New high-signal AI-slop rules: `swallowed-exception` and `checker-suppression`.
- Hero SVG banner (`assets/banner.svg`) and live repository status badges in `README.md`.

### Fixed
- Strip leading UTF-8 BOM (`\ufeff`) on line 1 of unified diffs so `test-deleted` and other rules match Windows-created files accurately.
- CI matrix updated to Python `3.10–3.12` on Ubuntu 26.04, Windows, and macOS.

## [0.1.0] - 2026-12-19

### Added
- Unified `git diff` parser and zero-dependency rules engine targeting AI-generated code slop.
- 0–100 AI Diff Risk Score (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`).
- `text`, `json`, and `markdown` output formats (PR-comment ready).
- Reusable GitHub Action (`action.yml`) and cross-platform CI workflow.
