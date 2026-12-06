"""Check that a static release contains the real snapshot produced for this build."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from urllib.parse import unquote

from pydantic import BaseModel

from services.ingestion.web_catalog import PublicCatalog

PUBLIC_ROUTES: tuple[str, ...] = (
    "",
    "vi",
    "wall",
    "vi/wall",
    "history",
    "vi/history",
    "macro-health",
    "vi/macro-health",
    "shop",
    "vi/shop",
    "examples",
    "vi/examples",
    "about",
    "vi/about",
    "play",
    "vi/play",
)

_ROOT_ATTR_RE = re.compile(r"""(?:href|src)=["'](/(?!/)[^"'#?]*)["']""")
_HEX_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class CollectionProvenance(BaseModel):
    run_id: str
    run_url: str | None = None
    run_sha: str | None = None
    artifact_id: str | None = None
    artifact_name: str = "open-prices-state"
    artifact_digest: str | None = None
    state_sha256: str | None = None


class SnapshotProvenance(BaseModel):
    path: str = "data/open-prices.json"
    sha256: str
    bytes: int
    generated_at: datetime
    source_observations: int
    eligible_observations: int
    published_observations: int
    history_series: int


class ReleaseManifest(BaseModel):
    schema_version: Literal[1] = 1
    repository: str | None = None
    source_sha: str
    source_ref: str | None = None
    publication_run_id: str | None = None
    publication_event: str | None = None
    published_at: datetime
    base_path: str | None = None
    collection: CollectionProvenance
    snapshot: SnapshotProvenance
    routes_verified: list[str]


def _normalize_base_path(base_path: str) -> str:
    cleaned = base_path.strip().rstrip("/")
    if not cleaned or not cleaned.startswith("/"):
        raise ValueError("base_path must start with '/' and name a non-root prefix")
    return cleaned


def _resolve_site_target(site_root: Path, relative: str) -> bool:
    decoded = unquote(relative).lstrip("/")
    if not decoded:
        return (site_root / "index.html").is_file()
    candidate = (site_root / decoded).resolve()
    try:
        candidate.relative_to(site_root)
    except ValueError as exc:
        raise ValueError(f"Asset or route reference escapes site root: {relative}") from exc
    return candidate.is_file() or (candidate / "index.html").is_file()


def verify_base_path_routes(
    site: Path,
    base_path: str,
    routes: Iterable[str] = PUBLIC_ROUTES,
) -> None:
    """Verify every built EN/VI page uses base_path on root-relative links and assets resolve."""
    prefix = _normalize_base_path(base_path)
    site_root = site.resolve()
    for route in routes:
        page = site_root / route / "index.html" if route else site_root / "index.html"
        html = page.read_text(encoding="utf-8")
        refs = _ROOT_ATTR_RE.findall(html)
        for ref in refs:
            if ref != prefix and not ref.startswith(f"{prefix}/"):
                raise ValueError(
                    f"Route {route or '/'} contains root-relative reference without basePath: {ref}"
                )
            sub = ref[len(prefix) :]
            if not _resolve_site_target(site_root, sub):
                raise ValueError(f"Route {route or '/'} references missing static target: {ref}")


def verify_web_export(
    snapshot: Path,
    site: Path,
    *,
    base_path: str | None = None,
) -> PublicCatalog:
    """Reject empty, sample or substituted data and missing EN/VI public routes.

    The existing catalog contract checks the exported schema. Byte equality keeps
    the static build from substituting an older snapshot after a successful export.
    This check does not claim that reported observations are live shelf prices.
    """
    original = snapshot.read_bytes()
    catalog = PublicCatalog.model_validate_json(original)
    if not catalog.observations:
        raise ValueError("The public snapshot must contain real observations")
    if not catalog.history.series:
        raise ValueError("The public snapshot must contain comparable real histories")
    published = site / "data/open-prices.json"
    if not published.is_file() or published.read_bytes() != original:
        raise ValueError("The static release does not contain the exported snapshot")
    for route in PUBLIC_ROUTES:
        if not (site / route / "index.html").is_file():
            raise ValueError(f"The static release is missing a public route: {route or '/'}")
    if base_path is not None:
        verify_base_path_routes(site, base_path, PUBLIC_ROUTES)
    return catalog


def build_release_manifest(
    snapshot: Path,
    site: Path,
    *,
    source_sha: str,
    collection_run_id: str,
    source_ref: str | None = None,
    repository: str | None = None,
    publication_run_id: str | None = None,
    publication_event: str | None = None,
    collection_run_sha: str | None = None,
    collection_artifact_id: str | None = None,
    collection_artifact_digest: str | None = None,
    collection_state_sha256: str | None = None,
    base_path: str | None = None,
    require_traceability: bool = False,
    published_at: datetime | None = None,
) -> ReleaseManifest:
    """Verify the static release and return a traceable manifest bound to deployed bytes."""
    catalog = verify_web_export(snapshot, site, base_path=base_path)
    deployed_bytes = (site / "data/open-prices.json").read_bytes()
    snapshot_sha256 = hashlib.sha256(deployed_bytes).hexdigest()

    clean_source_sha = source_sha.strip()
    clean_run_id = collection_run_id.strip()
    clean_artifact_digest = (collection_artifact_digest or "").strip() or None
    clean_state_sha = (collection_state_sha256 or "").strip() or None

    if require_traceability:
        if not _HEX_RE.fullmatch(clean_source_sha):
            raise ValueError("Release traceability requires a valid hex source_sha")
        if not clean_run_id.isdigit():
            raise ValueError("Release traceability requires a numeric collection_run_id")
        if not clean_artifact_digest and not clean_state_sha:
            raise ValueError(
                "Release traceability requires collection_artifact_digest "
                "or collection_state_sha256"
            )
    if clean_state_sha and not _SHA256_RE.fullmatch(clean_state_sha):
        raise ValueError("collection_state_sha256 must be a 64-character hex SHA-256 digest")
    if clean_artifact_digest and not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", clean_artifact_digest):
        raise ValueError("collection_artifact_digest must have format sha256:<64-hex>")

    clean_repo = (repository or "").strip() or None
    run_url = (
        f"https://github.com/{clean_repo}/actions/runs/{clean_run_id}"
        if clean_repo and clean_run_id.isdigit()
        else None
    )
    return ReleaseManifest(
        repository=clean_repo,
        source_sha=clean_source_sha or "unknown",
        source_ref=(source_ref or "").strip() or None,
        publication_run_id=(publication_run_id or "").strip() or None,
        publication_event=(publication_event or "").strip() or None,
        published_at=(published_at or datetime.now(UTC)).astimezone(UTC),
        base_path=_normalize_base_path(base_path) if base_path is not None else None,
        collection=CollectionProvenance(
            run_id=clean_run_id or "unknown",
            run_url=run_url,
            run_sha=(collection_run_sha or "").strip() or None,
            artifact_id=(collection_artifact_id or "").strip() or None,
            artifact_digest=clean_artifact_digest,
            state_sha256=clean_state_sha,
        ),
        snapshot=SnapshotProvenance(
            sha256=snapshot_sha256,
            bytes=len(deployed_bytes),
            generated_at=catalog.generated_at,
            source_observations=catalog.source_observations,
            eligible_observations=catalog.eligible_observations,
            published_observations=len(catalog.observations),
            history_series=len(catalog.history.series),
        ),
        routes_verified=[route or "/" for route in PUBLIC_ROUTES],
    )


def write_release_manifest(manifest_path: Path, manifest: ReleaseManifest, site: Path) -> None:
    """Atomically write the release manifest and verify it matches deployed snapshot bytes."""
    deployed_sha = hashlib.sha256((site / "data/open-prices.json").read_bytes()).hexdigest()
    if manifest.snapshot.sha256 != deployed_sha:
        raise ValueError("Release manifest snapshot digest does not match deployed bytes")
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    content = manifest.model_dump_json(indent=2) + "\n"
    with NamedTemporaryFile(
        mode="w", dir=manifest_path.parent, encoding="utf-8", delete=False
    ) as handle:
        temporary = Path(handle.name)
        handle.write(content)
    try:
        temporary.replace(manifest_path)
    finally:
        temporary.unlink(missing_ok=True)
    written = ReleaseManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    if written.snapshot.sha256 != deployed_sha:
        raise ValueError("Written release manifest failed read-back digest check")


def verify_release_manifest_file(
    manifest_path: Path,
    site: Path,
    *,
    expected_source_sha: str | None = None,
    require_traceability: bool = True,
) -> ReleaseManifest:
    """Validate a written release manifest against deployed snapshot bytes and source SHA."""
    if not manifest_path.is_file():
        raise ValueError(f"Release manifest not found: {manifest_path}")
    manifest = ReleaseManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    if manifest.snapshot.path != "data/open-prices.json":
        raise ValueError("Release manifest snapshot path must be data/open-prices.json")
    deployed_path = site / manifest.snapshot.path
    if not deployed_path.is_file():
        raise ValueError(f"Deployed snapshot missing for manifest: {manifest.snapshot.path}")
    deployed_bytes = deployed_path.read_bytes()
    deployed_sha = hashlib.sha256(deployed_bytes).hexdigest()
    if manifest.snapshot.sha256 != deployed_sha:
        raise ValueError("Release manifest snapshot sha256 does not match deployed bytes")
    if manifest.snapshot.bytes != len(deployed_bytes):
        raise ValueError("Release manifest snapshot byte length does not match deployed bytes")
    if (
        expected_source_sha is not None
        and manifest.source_sha.strip().lower() != expected_source_sha.strip().lower()
    ):
        raise ValueError(
            "Release manifest source_sha does not match expected checked-out source SHA"
        )
    if require_traceability:
        if not _HEX_RE.fullmatch(manifest.source_sha.strip()):
            raise ValueError("Release manifest requires a valid hex source_sha")
        if not manifest.collection.run_id.strip().isdigit():
            raise ValueError("Release manifest requires a numeric collection.run_id")
        if not manifest.collection.artifact_digest and not manifest.collection.state_sha256:
            raise ValueError(
                "Release manifest requires collection.artifact_digest or collection.state_sha256"
            )
    expected_routes = {route or "/" for route in PUBLIC_ROUTES}
    if not expected_routes.issubset(set(manifest.routes_verified)):
        raise ValueError("Release manifest is missing required verified EN/VI public routes")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--snapshot",
        type=Path,
        default=Path("apps/web/public/data/open-prices.json"),
    )
    parser.add_argument("--site", type=Path, default=Path("apps/web/out"))
    parser.add_argument("--base-path", default=None)
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--source-sha", default=os.getenv("GITHUB_SHA", ""))
    parser.add_argument("--source-ref", default=os.getenv("GITHUB_REF_NAME", ""))
    parser.add_argument("--repository", default=os.getenv("GITHUB_REPOSITORY", ""))
    parser.add_argument("--publication-run-id", default=os.getenv("GITHUB_RUN_ID", ""))
    parser.add_argument("--publication-event", default=os.getenv("GITHUB_EVENT_NAME", ""))
    parser.add_argument("--collection-run-id", default="")
    parser.add_argument("--collection-run-sha", default="")
    parser.add_argument("--collection-artifact-id", default="")
    parser.add_argument("--collection-artifact-digest", default="")
    parser.add_argument("--collection-state-sha256", default="")
    parser.add_argument("--require-traceability", action="store_true")
    args = parser.parse_args()

    if args.manifest is not None or args.require_traceability:
        manifest = build_release_manifest(
            args.snapshot,
            args.site,
            source_sha=args.source_sha,
            collection_run_id=args.collection_run_id,
            source_ref=args.source_ref,
            repository=args.repository,
            publication_run_id=args.publication_run_id,
            publication_event=args.publication_event,
            collection_run_sha=args.collection_run_sha,
            collection_artifact_id=args.collection_artifact_id,
            collection_artifact_digest=args.collection_artifact_digest,
            collection_state_sha256=args.collection_state_sha256,
            base_path=args.base_path,
            require_traceability=args.require_traceability,
        )
        if args.manifest is not None:
            write_release_manifest(args.manifest, manifest, args.site)
        print(
            f"Verified {manifest.snapshot.published_observations} real observations, "
            f"{manifest.snapshot.history_series} comparable histories, "
            f"{len(manifest.routes_verified)} routes, "
            f"snapshot sha256 {manifest.snapshot.sha256[:12]} "
            f"from source {manifest.source_sha[:12]} "
            f"and collection run {manifest.collection.run_id}."
        )
        return 0

    catalog = verify_web_export(args.snapshot, args.site, base_path=args.base_path)
    print(
        f"Verified {len(catalog.observations)} real observations, "
        f"{len(catalog.history.series)} comparable histories and all real routes."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
