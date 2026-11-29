from pathlib import Path

import yaml


def test_m10_hinglish_cases_marked_needs_review_until_signoff() -> None:
    cases = yaml.safe_load(Path("evals/golden_v2_emergency_hinglish.yaml").read_text())
    assert all(case.get("needs_review") is True for case in cases)


def test_m10_no_duplicate_ids_with_golden() -> None:
    from pathlib import Path

    ids = set()
    for name in ("golden.yaml", "golden_v2_emergency_hinglish.yaml"):
        data = yaml.safe_load((Path("evals") / name).read_text()) or []
        for case in data:
            assert case["id"] not in ids
            ids.add(case["id"])
