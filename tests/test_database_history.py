"""Protect legacy database settings and read-only price-history access."""

from datetime import date
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from services.api import main
from services.api.postgres_store import PostgresHistoryReader, PriceHistoryStatus
from services.database import database_url


def test_database_settings_prefer_process_and_accept_legacy_name(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=postgresql://file/db\n", encoding="utf-8")
    assert database_url(env_file=env_file, environ={"NEON_DB_URL": "postgresql://old/db"}) == (
        "postgresql://old/db"
    )
    assert database_url(environ={"DATABASE_URL": "new", "NEON_DB_URL": "old"}) == "new"
    assert database_url(environ={"DATABASE_URL": " ", "NEON_DB_URL": " old "}) == "old"
    assert database_url(env_file=env_file, environ={}) == "postgresql://file/db"
    assert database_url(environ={}) is None


@pytest.mark.parametrize("tables", [{"products", "snapshots", "bronze_raw_payloads"}, set()])
def test_history_reads_legacy_tables_without_writing(monkeypatch, tables) -> None:
    statements: list[str] = []

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, statement: str):
            statements.append(statement)
            return self

        def fetchall(self):
            return [(name,) for name in tables]

        def fetchone(self):
            if "public.snapshots" in statements[-1]:
                return (240, 2, date(2026, 12, 1))
            return (120,)

    def connect(url: str, **kwargs: Any):
        assert url == "postgresql://test/db"
        assert kwargs["connect_timeout"] == 5
        return Connection()

    monkeypatch.setattr(psycopg, "connect", connect)
    result = PostgresHistoryReader("postgresql://test/db").read_status()
    assert result.status == "connected"
    assert statements[0] == "SET TRANSACTION READ ONLY"
    assert all(statement.startswith(("SET ", "SELECT ")) for statement in statements)
    if tables:
        assert result.saved_observations == 240
        assert result.scrape_days == 2
        assert result.latest_scrape_date == date(2026, 12, 1)
    else:
        assert result.saved_observations is None
        assert result.catalog_products is None


def test_database_failure_does_not_expose_credentials(monkeypatch) -> None:
    secret = "postgresql://user:password@private-host/db"

    def fail(*args, **kwargs):
        raise psycopg.OperationalError(secret)

    monkeypatch.setattr(psycopg, "connect", fail)
    result = PostgresHistoryReader(secret).read_status()
    assert result.status == "unavailable"
    assert secret not in result.model_dump_json()


def test_unconfigured_database_does_not_invent_counts(monkeypatch) -> None:
    monkeypatch.setattr("services.api.postgres_store.application_database_url", lambda: None)
    result = PostgresHistoryReader().read_status()
    assert result.status == "not_configured"
    assert result.saved_observations is None


def test_history_endpoint_returns_reader_result(monkeypatch) -> None:
    expected = PriceHistoryStatus(status="connected", scrape_days=2, message="Saved history")
    monkeypatch.setattr(main._history_reader, "read_status", lambda: expected)
    response = TestClient(main.app).get("/api/v1/history/status")
    assert response.status_code == 200
    assert response.json()["scrape_days"] == 2
