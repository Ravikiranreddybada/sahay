from pathlib import Path

import yaml

EVALS = Path(__file__).parents[1] / "evals"


def test_m6_new_case_files_load_and_validate_schema() -> None:
    cases = yaml.safe_load((EVALS / "golden_v2_template.yaml").read_text())
    assert cases
    for case in cases:
        assert {"id", "language", "intent", "turns", "expect", "needs_review"} <= case.keys()


def test_m6_every_case_has_language_and_intent() -> None:
    cases = yaml.safe_load((EVALS / "golden_v2_template.yaml").read_text())
    assert all(case["language"] and case["intent"] for case in cases)


def test_m6_no_duplicate_case_ids() -> None:
    ids = []
    for path in EVALS.glob("*.yaml"):
        data = yaml.safe_load(path.read_text())
        if isinstance(data, list):
            ids.extend(item["id"] for item in data)
        elif isinstance(data, dict):
            ids.extend(item["id"] for item in data.get("cases", []))
    assert len(ids) == len(set(ids))


def test_m6_slice_report_includes_per_language_emergency_recall() -> None:
    from evals.run_evals import emergency_recall_by_language

    result = emergency_recall_by_language(
        [{"id": "emergency-en", "checks": {"emergency": True}}],
        {"emergency-en": {"language": "en", "expect": {"emergency": True}}},
    )
    assert result == {"en": 1.0}


def test_phase_e_emergency_report_lists_misses_and_false_alarms_by_language() -> None:
    from evals.emergency_report import report

    rows = report([
        {"id": "miss", "language": "te", "text": "hello", "emergency": True},
        {"id": "alarm", "language": "te", "text": "chest pain", "emergency": False},
    ])
    assert rows["te"]["missed"] == ["miss"] and rows["te"]["false_alarms"] == ["alarm"]


def test_phase_e_emergency_dev_set_has_no_misses_or_false_alarms() -> None:
    import yaml

    from evals.emergency_report import CASES, report

    rows = report(yaml.safe_load(CASES.read_text())["cases"])
    assert not any(row["missed"] or row["false_alarms"] for row in rows.values()), rows
