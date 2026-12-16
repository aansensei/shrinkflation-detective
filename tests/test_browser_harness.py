"""Unit tests for the repository-owned static export server used by browser acceptance."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from e2e.static_server import (
    DEFAULT_BASE_PATH,
    normalize_base_path,
    resolve_mounted_file,
    serve_static_export,
    verify_static_site_snapshot,
)


def _make_site(tmp_path: Path) -> tuple[Path, Path]:
    site = tmp_path / "out"
    (site / "data").mkdir(parents=True)
    (site / "vi/shop").mkdir(parents=True)
    (site / "index.html").write_text("<!doctype html><title>Home</title>", encoding="utf-8")
    (site / "vi/shop/index.html").write_text(
        "<!doctype html><title>Cửa hàng</title>", encoding="utf-8"
    )
    snapshot = tmp_path / "open-prices.json"
    snapshot.write_text(json.dumps({"schema_version": 1, "observations": []}), encoding="utf-8")
    (site / "data/open-prices.json").write_bytes(snapshot.read_bytes())
    return site, snapshot


def test_static_server_mounts_base_path_on_ephemeral_port_and_rejects_traversal(
    tmp_path: Path,
) -> None:
    site, snapshot = _make_site(tmp_path)
    secret = tmp_path / "outside.txt"
    secret.write_text("do not serve", encoding="utf-8")

    assert (
        resolve_mounted_file(site, DEFAULT_BASE_PATH, "/shrinkflation-detective/../../outside.txt")
        is None
    )
    assert resolve_mounted_file(site, DEFAULT_BASE_PATH, "/other-prefix/index.html") is None
    assert (
        resolve_mounted_file(site, DEFAULT_BASE_PATH, "/shrinkflation-detective/vi/shop/")
        == (site / "vi/shop/index.html").resolve()
    )

    with serve_static_export(site, expected_snapshot=snapshot) as base_url:
        assert base_url.startswith("http://127.0.0.1:")
        assert base_url.endswith(DEFAULT_BASE_PATH)
        with urllib.request.urlopen(f"{base_url}/") as resp:
            assert resp.status == 200
            assert "Home" in resp.read().decode("utf-8")
        with urllib.request.urlopen(f"{base_url}/vi/shop/") as resp:
            assert resp.status == 200
            assert "Cửa hàng" in resp.read().decode("utf-8")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"{base_url}/missing-route/")
        assert exc.value.code == 404


def test_verify_static_site_snapshot_rejects_mismatched_snapshot_and_bad_base_path(
    tmp_path: Path,
) -> None:
    site, snapshot = _make_site(tmp_path)
    verify_static_site_snapshot(site, expected_snapshot=snapshot)

    (site / "data/open-prices.json").write_text('{"tampered": true}', encoding="utf-8")
    with pytest.raises(ValueError, match="does not match"):
        verify_static_site_snapshot(site, expected_snapshot=snapshot)

    with pytest.raises(ValueError, match="base_path"):
        normalize_base_path("no-leading-slash")
    with pytest.raises(ValueError, match="base_path"):
        normalize_base_path("/")


def test_static_server_accepts_a_browser_connection_burst_while_listener_is_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import socket
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from http.server import ThreadingHTTPServer
    from urllib.parse import urlsplit

    entered, release = threading.Event(), threading.Event()
    original = ThreadingHTTPServer.process_request

    def gated(self, request, address):
        if not entered.is_set():
            entered.set()
            assert release.wait(5)
        original(self, request, address)

    monkeypatch.setattr(ThreadingHTTPServer, "process_request", gated)
    site, snapshot = _make_site(tmp_path)
    connections = []
    with serve_static_export(site, expected_snapshot=snapshot) as base:
        url = urlsplit(base)
        address = (url.hostname, url.port)
        first = socket.create_connection(address, timeout=2)
        try:
            assert entered.wait(2)

            def connect(_):
                try:
                    return socket.create_connection(address, timeout=1)
                except OSError:
                    return None

            with ThreadPoolExecutor(max_workers=16) as pool:
                connections = list(pool.map(connect, range(16)))
        finally:
            release.set()
            first.close()
            for connection in connections:
                if connection is not None:
                    connection.close()
    assert all(connection is not None for connection in connections)
    assert len(connections) == 16
