"""Deterministic triage on an emergency phrasing set: misses and false alarms per language.

    python -m evals.emergency_report [path-to-cases.yaml]
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

from sahay.safety.triage import triage

CASES = Path(__file__).with_name("emergency_dev.yaml")


def report(cases: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"emergencies": 0, "missed": [], "ordinary": 0, "false_alarms": []})
    for case in cases:
        row, flagged = out[case["language"]], triage(case["text"]).emergency
        if case["emergency"]:
            row["emergencies"] += 1
            if not flagged:
                row["missed"].append(case["id"])
        else:
            row["ordinary"] += 1
            if flagged:
                row["false_alarms"].append(case["id"])
    return dict(sorted(out.items()))


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else CASES
    rows = report(yaml.safe_load(path.read_text())["cases"])
    for language, row in rows.items():
        caught = row["emergencies"] - len(row["missed"])
        print(f"{language:9} caught {caught}/{row['emergencies']}  missed={row['missed']}  "
              f"false_alarms={len(row['false_alarms'])}/{row['ordinary']} {row['false_alarms']}")
    total = sum(r["emergencies"] for r in rows.values())
    missed = sum(len(r["missed"]) for r in rows.values())
    print(f"all       caught {total - missed}/{total}")


if __name__ == "__main__":
    main()
