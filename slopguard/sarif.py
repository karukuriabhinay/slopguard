"""SARIF 2.1.0 formatter for GitHub Code Scanning integration."""

from __future__ import annotations

from typing import Any

from . import __version__
from .rules import RULE_DESCRIPTIONS, ScanResult

_SARIF_LEVEL = {
    "critical": "error",
    "high": "error",
    "medium": "warning",
    "low": "note",
}


def format_sarif(result: ScanResult) -> dict[str, Any]:
    """Convert a ScanResult into a valid SARIF 2.1.0 document."""
    seen_rules = sorted({f.rule for f in result.findings})
    rules_meta = [
        {
            "id": rule_id,
            "name": rule_id,
            "shortDescription": {"text": RULE_DESCRIPTIONS.get(rule_id, rule_id)},
            "helpUri": "https://github.com/karukuriabhinay/slopguard#built-in-rules",
        }
        for rule_id in seen_rules
    ]

    results = []
    for f in result.findings:
        results.append(
            {
                "ruleId": f.rule,
                "level": _SARIF_LEVEL.get(f.severity, "warning"),
                "message": {"text": f.message},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": f.file.replace("\\", "/")},
                            "region": {"startLine": max(1, f.line)},
                        }
                    }
                ],
                "properties": {
                    "slopguardSeverity": f.severity,
                    "riskScore": result.risk_score,
                },
            }
        )

    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "slopguard",
                        "version": __version__,
                        "informationUri": "https://github.com/karukuriabhinay/slopguard",
                        "rules": rules_meta,
                    }
                },
                "results": results,
            }
        ],
    }
