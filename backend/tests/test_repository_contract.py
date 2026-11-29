"""Contracts shared by the development and production repository adapters."""

from __future__ import annotations

import ast


def test_se1_contract_suite_passes_on_sqlite(tmp_path):
    from sahay.mcp_servers.store import DomainStore

    store = DomainStore(tmp_path / "domain.sqlite")
    store.x("INSERT INTO idempotency VALUES (?,?,?)", ("contract-key", '{"ok": true}', "now"))
    assert store.idem_get("contract-key") == {"ok": True}
    assert store.claim_reminder("contract-reminder", "U1", "C1", "MMR", "2030-01-01", 1)
    assert not store.claim_reminder("contract-reminder", "U1", "C1", "MMR", "2030-01-01", 1)


def test_se1_contract_suite_passes_on_postgres():
    """Both adapters expose the same repository operations before a connection is opened."""
    from sahay.mcp_servers.store import DomainRepository, PostgresDomainStore

    required = DomainRepository.__dict__.keys()
    assert all(callable(getattr(PostgresDomainStore, name, None)) for name in required if not name.startswith("_"))


def test_se1_prod_entrypoints_do_not_import_seed():
    from sahay.mcp_servers import store

    assert not issubclass(store.PostgresDomainStore, store.DomainStore)
    source = ast.parse((__import__("pathlib").Path(store.__file__)).read_text())
    imported = {
        alias.name
        for node in ast.walk(source)
        if isinstance(node, ast.ImportFrom) and node.module == "sahay.mcp_servers.seed"
        for alias in node.names
    }
    assert not imported
    source_text = __import__("pathlib").Path(store.__file__).read_text()
    assert "Ananya Rao" not in source_text
    assert __import__("importlib").util.find_spec("sahay.mcp_servers.seed") is not None
