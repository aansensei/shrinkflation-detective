"""Recovery must preserve original bronze bytes even when fetch clocks differ."""

import gzip
import hashlib
import json

import pytest

from services.ingestion.batch_storage import (
    archive_batch_body,
    batch_content_identity,
    recover_batch_body,
)


def body(fetched="2026-12-02T12:17:00Z", records=None):
    return json.dumps({
        "source": "open_prices", "kind": "prices", "fetched_at": fetched,
        "source_snapshot_sha256": fetched, "license": "ODbL-1.0",
        "records": records or [{"key": "1", "operation": "upsert", "data": {
            "id": 1, "price": "2.50", "updated": fetched,
        }}],
    }).encode()


def test_content_identity_ignores_fetch_and_refresh_clocks_but_preserves_facts():
    first = body()
    assert batch_content_identity(first) == batch_content_identity(body("2026-12-03T12:17:00Z"))
    assert batch_content_identity(first) != batch_content_identity(first.replace(b"2.50", b"3.00"))
    assert batch_content_identity(first) != batch_content_identity(
        first.replace(b"prices", b"products")
    )
    assert batch_content_identity(first) != batch_content_identity(
        first.replace(b"ODbL-1.0", b"another-license")
    )


def test_content_identity_preserves_event_order_and_retirement():
    upsert = {"key": "1", "operation": "upsert", "data": {"id": 1, "price": "2.50"}}
    retire = {"key": "1", "operation": "retire", "data": None}
    assert batch_content_identity(body(records=[upsert, retire])) != batch_content_identity(
        body(records=[retire, upsert])
    )


def test_recovery_round_trip_preserves_bronze_hash_after_sqlite_body_is_unavailable(tmp_path):
    original = body()
    digest = hashlib.sha256(original).hexdigest()
    compressed = gzip.compress(original)
    path = archive_batch_body(tmp_path, digest, compressed)
    assert path.name == f"{digest}.json.gz"
    assert recover_batch_body(tmp_path, digest) == compressed
    recovered = gzip.decompress(recover_batch_body(tmp_path, digest))
    assert hashlib.sha256(recovered).hexdigest() == digest
    assert archive_batch_body(tmp_path, digest, gzip.compress(original, mtime=0)) == path


def test_corrupt_or_missing_recovery_copy_never_passes_verification(tmp_path):
    original = body()
    digest = hashlib.sha256(original).hexdigest()
    with pytest.raises(FileNotFoundError):
        recover_batch_body(tmp_path, digest)
    with pytest.raises(ValueError, match="checksum"):
        archive_batch_body(tmp_path, digest, gzip.compress(b"tampered"))
    path = archive_batch_body(tmp_path, digest, gzip.compress(original))
    path.write_bytes(gzip.compress(b"tampered"))
    with pytest.raises(ValueError, match="checksum"):
        recover_batch_body(tmp_path, digest)
    with pytest.raises(ValueError, match="checksum"):
        archive_batch_body(tmp_path, digest, gzip.compress(original))


@pytest.mark.parametrize("digest", ["../escape", "A" * 64, "0" * 63])
def test_recovery_rejects_invalid_object_names(tmp_path, digest):
    with pytest.raises(ValueError, match="SHA-256"):
        recover_batch_body(tmp_path, digest)
