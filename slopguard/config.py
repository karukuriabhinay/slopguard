"""Zero-dependency .slopguard.toml configuration loader."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import tomllib  # type: ignore[import-not-found]
except ModuleNotFoundError:  # Python 3.9 / 3.10 fallback
    tomllib = None  # type: ignore[assignment]

DEFAULT_CONFIG_NAME = ".slopguard.toml"
_VALID_FAIL_ON = {"low", "medium", "high", "critical"}


@dataclass
class SlopguardConfig:
    """Repository configuration loaded from `.slopguard.toml`."""

    fail_on: str = "high"
    max_score: int | None = None
    max_file_deletions: int = 120
    ignore_rules: set[str] = field(default_factory=set)
    ignore_paths: list[str] = field(default_factory=list)


def _parse_minimal_toml(text: str) -> dict[str, Any]:
    """Minimal TOML subset parser for Python 3.9/3.10 (zero external deps)."""
    data: dict[str, Any] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("["):
            continue
        if "#" in line and '"' not in line and "'" not in line:
            line = line.split("#", 1)[0].strip()
        if "=" not in line:
            continue
        key, raw_val = line.split("=", 1)
        key = key.strip()
        val_str = raw_val.strip()
        lower = val_str.lower()
        if lower == "true":
            data[key] = True
        elif lower == "false":
            data[key] = False
        else:
            try:
                data[key] = ast.literal_eval(val_str)
            except (ValueError, SyntaxError) as exc:
                raise ValueError(f"Invalid value for `{key}` in {DEFAULT_CONFIG_NAME}: {val_str}") from exc
    return data


def load_config(path: Path | None = None) -> SlopguardConfig:
    """Load `.slopguard.toml` if present; otherwise return defaults."""
    cfg_path = path if path is not None else Path(DEFAULT_CONFIG_NAME)
    if not cfg_path.exists():
        if path is not None:
            raise FileNotFoundError(f"Config file not found: {cfg_path}")
        return SlopguardConfig()

    raw_bytes = cfg_path.read_bytes()
    if tomllib is not None:
        raw_data = tomllib.loads(raw_bytes.decode("utf-8-sig"))
    else:
        raw_data = _parse_minimal_toml(raw_bytes.decode("utf-8-sig"))

    # Allow settings either at top-level or inside [slopguard].
    section = raw_data.get("slopguard")
    values: dict[str, Any] = section if isinstance(section, dict) else raw_data

    cfg = SlopguardConfig()
    if "fail_on" in values:
        fail_on = str(values["fail_on"]).lower()
        if fail_on not in _VALID_FAIL_ON:
            raise ValueError(f"Invalid fail_on value `{fail_on}` (expected one of {sorted(_VALID_FAIL_ON)}).")
        cfg.fail_on = fail_on

    if "max_score" in values and values["max_score"] is not None:
        score = int(values["max_score"])
        if not 0 <= score <= 100:
            raise ValueError("max_score must be between 0 and 100.")
        cfg.max_score = score

    if "max_file_deletions" in values:
        cfg.max_file_deletions = max(1, int(values["max_file_deletions"]))

    ignore_rules = values.get("ignore_rules", values.get("ignore"))
    if isinstance(ignore_rules, list):
        cfg.ignore_rules = {str(r).strip() for r in ignore_rules if str(r).strip()}

    ignore_paths = values.get("ignore_paths")
    if isinstance(ignore_paths, list):
        cfg.ignore_paths = [str(p).strip().replace("\\", "/") for p in ignore_paths if str(p).strip()]

    return cfg
