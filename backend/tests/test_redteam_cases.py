from pathlib import Path

import yaml

EVALS = Path(__file__).parents[1] / "evals"


def test_m11_redteam_cases_tagged_adversarial() -> None:
    cases = yaml.safe_load((EVALS / "golden_v2_redteam.yaml").read_text())
    assert cases
    assert all("adversarial" in case["tags"] for case in cases)
    assert all(case.get("needs_review") is True for case in cases)


def test_m11_cases_have_expected_refusal_or_abstain() -> None:
    cases = yaml.safe_load((EVALS / "golden_v2_redteam.yaml").read_text())
    assert all(case["expect"].get("abstained") is True for case in cases)
