from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from sahay.store.migrate import apply_migrations


class FakeDatabase:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.applied: dict[str, str | None] = {}
        self.executed: list[tuple[str, bool]] = []

    def connect(self, _database_url: str) -> FakeConnection:
        return FakeConnection(self)


class FakeTransaction:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    def __enter__(self) -> None:
        self.connection.autocommit = False

    def __exit__(self, *_args: Any) -> None:
        self.connection.autocommit = True


class FakeConnection:
    def __init__(self, database: FakeDatabase) -> None:
        self.database = database
        self.autocommit = True

    def __enter__(self) -> FakeConnection:
        return self

    def __exit__(self, *_args: Any) -> None:
        return None

    def cursor(self) -> FakeCursor:
        return FakeCursor(self)

    def transaction(self) -> FakeTransaction:
        return FakeTransaction(self)


class FakeCursor:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection
        self.result: Any = None

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *_args: Any) -> None:
        return None

    def execute(self, sql: str, params: tuple[Any, ...] | None = None) -> None:
        database = self.connection.database
        normalized = " ".join(sql.split())
        if "pg_advisory_lock(" in normalized:
            database.lock.acquire()
        elif "pg_advisory_unlock(" in normalized:
            database.lock.release()
        elif normalized.startswith("SELECT version, checksum"):
            self.result = list(database.applied.items())
        elif normalized.startswith("UPDATE schema_migrations SET checksum"):
            assert params is not None
            database.applied[str(params[1])] = str(params[0])
        elif normalized.startswith("INSERT INTO schema_migrations"):
            assert params is not None
            database.applied[str(params[0])] = str(params[1])
        elif normalized.startswith(("CREATE TABLE", "ALTER TABLE")):
            return
        else:
            database.executed.append((normalized, self.connection.autocommit))

    def fetchall(self) -> Any:
        return self.result


def _write(directory: Path, name: str, sql: str) -> None:
    (directory / name).write_text(sql)


def _run(database: FakeDatabase, directory: Path) -> None:
    apply_migrations("postgresql://test", directory, connect=database.connect)


def test_se6_two_runners_do_not_double_apply(tmp_path: Path) -> None:
    _write(tmp_path, "001_first.sql", "SELECT 1;")
    database = FakeDatabase()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _index: _run(database, tmp_path), range(2)))

    assert database.executed == [("SELECT 1;", False)]


def test_se6_changed_applied_file_is_rejected(tmp_path: Path) -> None:
    _write(tmp_path, "001_first.sql", "SELECT 1;")
    database = FakeDatabase()
    _run(database, tmp_path)
    _write(tmp_path, "001_first.sql", "SELECT 2;")

    with pytest.raises(RuntimeError, match="checksum mismatch.*001_first"):
        _run(database, tmp_path)


def test_se6_concurrently_statement_runs_outside_transaction(tmp_path: Path) -> None:
    _write(tmp_path, "001_first.sql", "CREATE INDEX CONCURRENTLY idx ON items (id);")
    database = FakeDatabase()

    _run(database, tmp_path)

    assert database.executed == [
        ("CREATE INDEX CONCURRENTLY idx ON items (id);", True),
    ]


def test_se6_idempotent_rerun(tmp_path: Path) -> None:
    _write(tmp_path, "001_first.sql", "SELECT 1;")
    database = FakeDatabase()

    _run(database, tmp_path)
    _run(database, tmp_path)

    assert database.executed == [("SELECT 1;", False)]
