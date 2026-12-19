# Changelog

## [0.1.0] - 2026-12-19

### Added
- Unified `git diff` parser and zero-dependency rules engine targeting AI-generated code slop.
- 10 built-in checks: `secret-leak`, `placeholder-comment`, `test-skipped`, `test-deleted`, `trivially-true-assert`, `assertion-removed`, `stub-body`, `unsafe-pattern`, `debug-leftover`, `todo-added`, and `mass-deletion`.
- 0–100 AI Diff Risk Score (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`).
- `text`, `json`, and `markdown` output formats (PR-comment ready).
- Reusable GitHub Action (`action.yml`) and cross-platform CI workflow.
