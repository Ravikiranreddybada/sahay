"""Apply durable-outbox schema migrations before an API/worker rollout."""

from __future__ import annotations

from ..config import get_settings
from .outbox import apply_postgres_migrations


def main() -> None:
    settings = get_settings()
    if not settings.database_url:
        raise SystemExit("SAHAY_DATABASE_URL is required for Postgres migrations")
    apply_postgres_migrations(settings.database_url)


if __name__ == "__main__":
    main()
