import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from sahay.config import Settings
from sahay.mcp_servers import servers


def test_p0b_mcp_prod_requires_database_url(monkeypatch):
    monkeypatch.setattr(servers, "get_settings", lambda: Settings(env="prod", database_url=None))
    monkeypatch.setattr(sys, "argv", ["servers", "orders"])
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        servers.main()


def test_p0b_mcp_prod_never_reseeds(monkeypatch):
    monkeypatch.setattr(servers, "_store", None)
    monkeypatch.setattr(servers, "get_settings", lambda: Settings(env="prod", database_url="postgresql://example/test"))
    domain = Mock(side_effect=AssertionError("SQLite seed path called"))
    postgres = Mock(return_value=object())
    monkeypatch.setattr(servers, "DomainStore", domain)
    monkeypatch.setattr(servers, "PostgresDomainStore", postgres)
    assert servers.store() is postgres.return_value
    domain.assert_not_called()


def test_p0b_mcp_dev_still_boots_sqlite(monkeypatch, tmp_path):
    monkeypatch.setattr(servers, "_store", None)
    monkeypatch.setattr(servers, "get_settings", lambda: Settings(env="dev", data_dir=tmp_path, database_url=None))
    assert isinstance(servers.store(), servers.DomainStore)


def test_p0b_terraform_connects_mcp_and_scales_on_real_metric():
    text = (Path(__file__).resolve().parents[2] / "infra/terraform/services.tf").read_text()
    mcp = text.split('resource "aws_ecs_task_definition" "mcp"', 1)[1].split('resource "aws_ecs_service" "mcp"', 1)[0]
    assert 'SAHAY_DATABASE_URL' in mcp
    assert 'ECSServiceAverageCPUUtilization' in text
    assert 'InFlightTurnsPerTask' not in text
    assert 'ignore_changes = [desired_count]' in text
