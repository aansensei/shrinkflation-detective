"""Apply only the additive bronze tables required by the daily collector."""

import os
from pathlib import Path

from services.database import application_database_url
from services.ingestion.bronze_sink import connect_database


def main() -> int:
    try:
        url = application_database_url()
        if url:
            os.environ["DATABASE_URL"] = url
        connection = connect_database()
        try:
            migration = Path(__file__).resolve().parents[2] / "db/postgres/002_bronze_landing.sql"
            with connection.transaction():
                connection.execute(migration.read_text(encoding="utf-8"))
            print(
                "Bronze tables are ready. Existing product and snapshot tables were not migrated."
            )
        finally:
            connection.close()
        return 0
    except Exception:
        print("Bronze preparation failed. Raw collection will still be attempted.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
