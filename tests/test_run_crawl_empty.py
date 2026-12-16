"""Scheduled retailer ingestion must fail if it publishes nothing."""

from types import SimpleNamespace

import pytest

from services.ingestion import run_crawl


@pytest.mark.parametrize("batches", [[], [("groceries", [], SimpleNamespace(
    sha256="a" * 64, meta={}, fetched_at_utc="2026-12-15T00:00:00+00:00", relative_path="fixture",
))]])
def test_empty_crawl_fails_loudly(monkeypatch, batches):
    monkeypatch.setattr(run_crawl.KrogerCredentials, "from_env", lambda: None)
    monkeypatch.setattr(run_crawl, "KrogerClient", lambda _: SimpleNamespace(
        crawl_and_land=lambda **kwargs: batches))
    monkeypatch.setattr(run_crawl, "RetailEventPublisher", lambda: SimpleNamespace(
        publish_batch=lambda *args, **kwargs: 0))
    with pytest.raises(RuntimeError, match="no publishable events"):
        run_crawl.main()
