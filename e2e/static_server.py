"""Ephemeral static HTTP server mounting apps/web/out at the configured basePath."""

from __future__ import annotations

import hashlib
import mimetypes
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

DEFAULT_BASE_PATH = "/shrinkflation-detective"


def normalize_base_path(base_path: str) -> str:
    cleaned = base_path.strip().rstrip("/")
    if not cleaned or not cleaned.startswith("/"):
        raise ValueError("base_path must start with '/' and name a non-root prefix")
    return cleaned


def verify_static_site_snapshot(site_dir: Path, expected_snapshot: Path | None = None) -> None:
    """Confirm the built static export exists and matches the supplied public snapshot."""
    if not site_dir.is_dir():
        raise FileNotFoundError(f"Static export directory not found: {site_dir}")
    if not (site_dir / "index.html").is_file():
        raise FileNotFoundError(f"Missing root index.html in static export: {site_dir}")
    if expected_snapshot is not None:
        if not expected_snapshot.is_file():
            raise FileNotFoundError(f"Expected snapshot file not found: {expected_snapshot}")
        deployed_snapshot = site_dir / "data" / expected_snapshot.name
        if not deployed_snapshot.is_file():
            raise FileNotFoundError(
                f"Missing deployed snapshot in static export: {deployed_snapshot}"
            )
        expected_hash = hashlib.sha256(expected_snapshot.read_bytes()).hexdigest()
        deployed_hash = hashlib.sha256(deployed_snapshot.read_bytes()).hexdigest()
        if expected_hash != deployed_hash:
            raise ValueError(
                f"Static export data/{expected_snapshot.name} does not match "
                "supplied public snapshot"
            )
    else:
        candidates = [
            site_dir / "data" / "package-size-study.json",
            site_dir / "data" / "open-prices.json",
        ]
        if not any(candidate.is_file() for candidate in candidates):
            raise FileNotFoundError(
                f"Missing deployed snapshot in static export: {candidates[0]}"
            )


def resolve_mounted_file(site_root: Path, base_path: str, raw_request_path: str) -> Path | None:
    """Resolve an HTTP path under base_path to a safe file inside site_root."""
    prefix = normalize_base_path(base_path)
    parsed = unquote(urlsplit(raw_request_path).path)
    if parsed == prefix:
        rel = ""
    elif parsed.startswith(prefix + "/"):
        rel = parsed[len(prefix) + 1 :]
    else:
        return None

    # Reject explicit traversal segments before resolving.
    parts = [part for part in rel.split("/") if part]
    if any(part in (".", "..") for part in parts):
        return None

    root = site_root.resolve()
    candidate = (root / rel).resolve() if rel else root
    try:
        candidate.relative_to(root)
    except ValueError:
        return None

    if candidate.is_file():
        return candidate
    if candidate.is_dir():
        index_file = candidate / "index.html"
        if index_file.is_file():
            return index_file
    return None


def _make_handler(site_root: Path, base_path: str) -> type[BaseHTTPRequestHandler]:
    prefix = normalize_base_path(base_path)

    class MountedStaticHandler(BaseHTTPRequestHandler):
        def _serve(self, *, send_body: bool) -> None:
            target = resolve_mounted_file(site_root, prefix, self.path)
            if target is None:
                self.send_error(HTTPStatus.NOT_FOUND, "Not found")
                return
            data = target.read_bytes()
            content_type, _ = mimetypes.guess_type(str(target))
            if not content_type:
                content_type = "application/octet-stream"
            if content_type.startswith("text/") or content_type in (
                "application/javascript",
                "application/json",
                "image/svg+xml",
            ):
                content_type = f"{content_type}; charset=utf-8"
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if send_body:
                self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            self._serve(send_body=True)

        def do_HEAD(self) -> None:  # noqa: N802
            self._serve(send_body=False)

        def log_message(self, format: str, *args: object) -> None:
            return

    return MountedStaticHandler


class StaticExportServer(ThreadingHTTPServer):
    # Chunk and prefetch bursts must queue while the listener is busy starting handlers.
    request_queue_size = 128


@contextmanager
def serve_static_export(
    site_dir: Path,
    *,
    base_path: str = DEFAULT_BASE_PATH,
    expected_snapshot: Path | None = None,
) -> Iterator[str]:
    """Serve site_dir at base_path on an ephemeral localhost port and yield its base URL."""
    prefix = normalize_base_path(base_path)
    verify_static_site_snapshot(site_dir, expected_snapshot=expected_snapshot)
    handler = _make_handler(site_dir.resolve(), prefix)
    server = StaticExportServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}{prefix}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
