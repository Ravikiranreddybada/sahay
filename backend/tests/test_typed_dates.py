from datetime import UTC, datetime
from pathlib import Path

import pytest

from sahay.mcp_servers.servers import consent_is_active, parse_clinical_datetime


def test_d6_consent_expiry_compares_dates_not_strings() -> None:
    now = datetime(2026, 11, 27, 12, tzinfo=UTC)
    assert consent_is_active("2026-11-27T13:00:00+00:00", now=now)
    assert not consent_is_active("2026-11-27T11:00:00+00:00", now=now)


def test_d6_bad_date_rejected() -> None:
    with pytest.raises(ValueError, match="invalid clinical date"):
        parse_clinical_datetime("tomorrow-ish")


def test_d6_fk_blocks_orphan_rows() -> None:
    sql = (Path(__file__).parents[1] / "migrations" / "012_typed_dates.sql").read_text().lower()
    assert "foreign key (member_id) references members(member_id)" in sql
    assert "check (status in" in sql
