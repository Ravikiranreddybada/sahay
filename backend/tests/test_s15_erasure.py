from pathlib import Path


def test_s15_erasure_response_states_backup_retention_window() -> None:
    source = Path("sahay/api/records_routes.py").read_text()
    assert '"backup_erasure_window_days": agent.deps.settings.backup_retention_days' in source
    doc = Path("../docs/10-production-plan/erasure-backup-gap.md").read_text()
    assert "seven days" in doc.lower()
    assert "expire" in doc.lower()
