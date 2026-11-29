from pathlib import Path

from sahay.mcp_servers.store import SCHEMA


USER_INDEXES = {
    "children": "user_id",
    "orders": "user_id",
    "lab_bookings": "user_id",
    "consults": "user_id",
    "claims": "user_id",
    "surgeries": "user_id",
    "reminders": "user_id",
    "reminder_log": "user_id",
    "members": "account_user_id",
    "consents": "grantee_user_id",
}
MEMBER_INDEXES = {
    "vaccine_doses": "child_id",
    "medications": "member_id",
    "lab_results": "member_id",
    "appointments": "member_id",
}


def test_d5_every_user_keyed_table_has_index() -> None:
    normalized = " ".join(SCHEMA.lower().split())
    for table, first_column in (USER_INDEXES | MEMBER_INDEXES).items():
        expected = f" on {table}({first_column}"
        assert expected in normalized, f"missing leading index for {table}.{first_column}"


def test_d5_migration_idempotent() -> None:
    migration = Path(__file__).parents[1] / "migrations" / "011_indexes.sql"
    sql = migration.read_text().lower()
    assert sql.count("create index concurrently if not exists") >= len(USER_INDEXES | MEMBER_INDEXES)
