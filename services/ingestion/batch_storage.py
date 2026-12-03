"""Opt-in content identity and recovery objects, independent of delivery state.

The collector does not call these helpers. Existing bronze hashes address complete
envelopes, so content identities cannot replace them without a migration manifest.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from pathlib import Path

from services.ingestion.open_prices import canonical


def batch_content_identity(body: bytes) -> str:
    """Identify analytical changes independently of export and fetch clocks.

    Order and repeated operations remain significant. This identifies content,
    not an occurrence of a transition. A separate ordered manifest must preserve
    every occurrence, including a return to a previously observed value.
    """
    envelope = json.loads(body)
    records = []
    for change in envelope["records"]:
        data = change["data"]
        records.append({
            **change,
            "data": None if data is None else {
                key: value for key, value in data.items()
                if key not in {"updated", "source_last_synced"}
            },
        })
    content = {
        "identity_version": 1,
        "source": envelope["source"],
        "kind": envelope["kind"],
        "license": envelope["license"],
        "records": records,
    }
    return hashlib.sha256(canonical(content)).hexdigest()


def _object_path(folder: Path, digest: str) -> Path:
    if re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise ValueError("A lowercase SHA-256 digest is required")
    return folder / digest[:2] / f"{digest}.json.gz"


def _verify(compressed: bytes, digest: str) -> None:
    if hashlib.sha256(gzip.decompress(compressed)).hexdigest() != digest:
        raise ValueError("Recovery object checksum mismatch")


def archive_batch_body(folder: Path, digest: str, compressed: bytes) -> Path:
    """Store and read back an exact recoverable bronze envelope without database access.

    The uncompressed digest matches BronzeSink. Compression clocks may differ.
    An existing corrupt object is rejected, never silently replaced.
    """
    path = _object_path(folder, digest)
    _verify(compressed, digest)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open("xb") as output:
            output.write(compressed)
    recover_batch_body(folder, digest)
    return path


def recover_batch_body(folder: Path, digest: str) -> bytes:
    """Return a verified original envelope for resending under its original bronze hash."""
    compressed = _object_path(folder, digest).read_bytes()
    _verify(compressed, digest)
    return compressed
