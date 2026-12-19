"""Allow running via `python -m slopguard`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
