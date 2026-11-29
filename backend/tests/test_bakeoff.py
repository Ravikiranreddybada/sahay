from pathlib import Path


def test_m_l4_0_bakeoff_script_runs_with_offline_engine(tmp_path, monkeypatch) -> None:
    from evals.bakeoff import evaluate_candidate

    result = evaluate_candidate("offline-fixture", offline=True, max_cases=1, output_dir=tmp_path)
    assert result["candidate"] == "offline-fixture"
    assert result["sets"]["golden"]["cases"] == 1
    assert result["sets"]["heldout"]["cases"] == 1
    assert (tmp_path / "offline-fixture.json").exists()


def test_m_l4_0_report_has_all_columns() -> None:
    report = Path("../docs/10-production-plan/bakeoff-results.md").read_text()
    for heading in ("Candidate", "Pass rate", "Emergency recall", "Latency p50", "Latency p95", "Cost", "Tokens"):
        assert heading in report
    assert "TEMPLATE" in report
