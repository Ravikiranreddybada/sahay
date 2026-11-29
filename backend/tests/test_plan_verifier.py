from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
VERIFY = ROOT / "docs" / "10-production-plan" / "verify.sh"


def _verify(work_order: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(VERIFY), work_order],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )


def test_plan_verifier_recognizes_every_phase_2_and_3_work_order() -> None:
    ids = (
        "S-13",
        "S-14",
        "S-15",
        "R-14",
        "M-10",
        "M-11",
        "M-12",
        "M-13",
        "M-14",
        "M-15",
        "M-16",
    )

    unknown = [work_order for work_order in ids if _verify(work_order).returncode == 64]

    assert unknown == []


def test_plan_coverage_includes_all_human_decisions() -> None:
    result = _verify("coverage")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "10 human decisions" in result.stdout


def test_open_human_decisions_do_not_report_engineering_blocked() -> None:
    for work_order in ("D-11", "S-4", "P23-S3", "M-13"):
        result = _verify(work_order)
        assert "BLOCKED" not in result.stdout, (work_order, result.stdout)
