from datetime import date, timedelta

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from sahay.mcp_servers import servers
from sahay.mcp_servers.store import DomainStore


@pytest.fixture
def family(tmp_path, monkeypatch):
    db = DomainStore(tmp_path / "family.db")
    monkeypatch.setattr(servers, "_store", db)
    for member_id, name in [("son1", "Arun"), ("son2", "Bala"), ("son3", "Chirag")]:
        db.x("INSERT INTO members VALUES (?,?,?,?,?)", (member_id, "family-user", name, "son", "2010-01-01"))
    for member_id in ("son1", "son2"):
        db.x("INSERT INTO consents VALUES (?,?,?,?,?,?,?)", ("consent-" + member_id, member_id, "family-user", "medications", "2020-01-01", (date.today() + timedelta(days=10)).isoformat(), 0))
    return db


def test_s7_two_sons_raises_with_options(family):
    with pytest.raises(ToolError) as exc:
        servers._member("family-user", "son", "medications")
    assert "Arun" in str(exc.value) and "Bala" in str(exc.value)


def test_s7_single_match_unchanged(family):
    assert servers._member("family-user", "Arun", "medications")["member_id"] == "son1"


def test_s7_unconsented_member_never_listed_as_option(family):
    with pytest.raises(ToolError) as exc:
        servers._member("family-user", "son", "medications")
    assert "Chirag" not in str(exc.value)
