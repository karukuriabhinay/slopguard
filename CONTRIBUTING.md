# Contributing to slopguard

Contributions — especially new real-world AI diff failure rules and false-positive fixes — are welcome!

## Local setup

```bash
git clone https://github.com/karukuriabhinay/slopguard.git
cd slopguard
pip install -e .
python -m unittest discover -s tests -v
```

## Principles

1. **Zero dependencies** — Python 3.9+ standard library only.
2. **High signal, low noise** — every rule should catch real bugs introduced during AI-assisted edits.
3. **Never leak secrets** — mask matched credentials before formatting output.
4. **Cross-platform** — keep tests green on Linux, macOS, and Windows.
