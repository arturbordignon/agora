"""Drop and re-migrate a disposable database (used by end-to-end tests).

Refuses any database whose name does not end in _test or _e2e, so it cannot
be pointed at development or production data by mistake.

    uv run python scripts/reset_database.py postgresql+psycopg://agora@localhost:5434/agora_e2e
"""

from __future__ import annotations

import sys

from sqlalchemy import create_engine, make_url, text

from agora.config import SecretStore, load_settings
from agora.database import migrate


def main() -> None:
    url = make_url(sys.argv[1])
    if not (url.database or "").endswith(("_test", "_e2e")):
        raise SystemExit(f"refusing to reset {url.database!r}: name must end in _test or _e2e")
    if url.password is None:
        password = SecretStore(load_settings().secrets_dir).get("database_password")
        url = url.set(password=password)
    rendered = url.render_as_string(hide_password=False)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        ).scalar()
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()
    engine = create_engine(rendered)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    engine.dispose()
    migrate.upgrade(rendered)
    print(f"reset {url.database}")


if __name__ == "__main__":
    main()
