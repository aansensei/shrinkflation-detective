"""Check that a static release contains the real snapshot produced for this build."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from urllib.parse import unquote

from pydantic import BaseModel

from services.ingestion.quantity_evidence import (
    DEFAULT_REGISTRY_PATH,
    verify_exported_quantity_evidence,
)
from services.ingestion.web_catalog import PublicCatalog
from services.ml.matching.frozen_scoring import (
    FrozenScoringError,
    load_and_verify_frozen_bundle,
)
from services.ml.matching.schema import MatchingQueueArtifact, QueueUnavailablePayload

PUBLIC_ROUTES: tuple[str, ...] = (
    "",
    "vi",
    "findings",
    "vi/findings",
    "method",
    "vi/method",
    "wall",
    "vi/wall",
    "history",
    "vi/history",
    "macro-health",
    "vi/macro-health",
    "lab",
    "vi/lab",
    "shop",
    "vi/shop",
    "shop/tools",
    "vi/shop/tools",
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


class QuantityEvidenceProvenance(BaseModel):
    path: str = "data/quantity-evidence.json"
    sha256: str
    bytes: int
    registry_sha256: str
    case_count: int
    matched_series_count: int


class MatchingQueueProvenance(BaseModel):
    path: str = "matching-queue.json"
    availability: Literal["ready", "unavailable"]
    sha256: str
    bytes: int
    cohort: str | None = None
    capture_id: str | None = None
    capture_sha256: str | None = None
    source_state_sha256: str | None = None
    bundle_id: str | None = None
    bundle_sha256: str | None = None
    model_parameters_sha256: str | None = None
    feature_schema_sha256: str | None = None
    feature_implementation_sha256: str | None = None
    model_version: str | None = None
    score_kind: str | None = None
    threshold_scale: str | None = None
    gate_status: str | None = None
    probability_calibrated: bool | None = None
    generated_at: datetime | None = None
    expires_at: datetime | None = None
    item_count: int | None = None
    unavailable_reason: str | None = None


class DeployedArtifactProvenance(BaseModel):
    path: str
    sha256: str
    bytes: int


class ResearchProvenance(BaseModel):
    package_size_study: DeployedArtifactProvenance
    package_size_precision: DeployedArtifactProvenance
    package_size_sample_design: DeployedArtifactProvenance | None = None
    package_size_precision_combined: DeployedArtifactProvenance | None = None


RESEARCH_ARTIFACT_PATHS = {
    "package_size_study": "data/package-size-study.json",
    "package_size_precision": "data/package-size-precision.json",
}


FORECAST_DISTRIBUTION_PATH = "data/forecast-feasibility-distribution.json"
SAMPLE_DESIGN_PATH = "data/package-size-sample-design.json"
COMBINED_PRECISION_PATH = "data/package-size-precision-combined.json"


def _check_sample_design(data: bytes, study: bytes) -> None:
    """The aggregate sample allocation must add up to the study population and sample."""
    design = json.loads(data)
    study_artifact = json.loads(study)
    headline = study_artifact["headline"]
    population = headline["total_reductions"] + headline["total_enlargements"]
    sample = study_artifact["provenance"]["verification_sample_size"]
    strata = design.get("strata") if isinstance(design, dict) else None
    if (
        not isinstance(strata, list)
        or not re.fullmatch(r"[0-9a-f]{64}", str(design.get("manifest_sha256")))
        or design.get("population_size") != population
        or design.get("sample_size") != sample
        or sum(int(item["population"]) for item in strata) != population
        or sum(int(item["sample"]) for item in strata) != sample
        or any(int(item["sample"]) > int(item["population"]) for item in strata)
    ):
        raise ValueError("Deployed package size sample design does not match the study")


def _check_forecast_distribution(
    data: bytes, generated_at: datetime, state_sha256: str | None
) -> None:
    """The aggregate series length and gap bins must agree with the snapshot they describe."""
    artifact = json.loads(data)
    if not isinstance(artifact, dict) or artifact.get("schema_version") != 1:
        raise ValueError("Deployed forecast distribution must be a schema version 1 object")
    if datetime.fromisoformat(str(artifact.get("as_of"))) != generated_at:
        raise ValueError("Forecast distribution as_of does not match the snapshot generated_at")
    if state_sha256 and artifact.get("state_sha256") != state_sha256:
        raise ValueError("Forecast distribution state_sha256 does not match the collection state")
    for bins_key, total_key in (("longest_run_bins", "series"), ("gap_bins", "gap_pairs")):
        bins = artifact.get(bins_key)
        total = artifact.get(total_key)
        if (
            not isinstance(bins, list)
            or not isinstance(total, int)
            or sum(int(item["count"]) for item in bins) != total
        ):
            raise ValueError(f"Forecast distribution {bins_key} does not sum to {total_key}")


def _forecast_distribution_provenance(
    site: Path, generated_at: datetime, state_sha256: str | None
) -> DeployedArtifactProvenance | None:
    """Bind the aggregate series distribution to the manifest when the build produced it."""
    path = site / FORECAST_DISTRIBUTION_PATH
    if not path.is_file():
        return None
    data = path.read_bytes()
    _check_forecast_distribution(data, generated_at, state_sha256)
    return DeployedArtifactProvenance(
        path=FORECAST_DISTRIBUTION_PATH, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data)
    )


def _research_provenance(site: Path) -> ResearchProvenance | None:
    """Bind the deployed USDA study and its precision file to the manifest by content hash."""
    present = {name: site / path for name, path in RESEARCH_ARTIFACT_PATHS.items()}
    found = [name for name, path in present.items() if path.is_file()]
    if not found:
        return None
    if len(found) != len(present):
        raise ValueError("Deployed package size study and precision files must ship together")
    entries: dict[str, DeployedArtifactProvenance] = {}
    for name, path in present.items():
        data = path.read_bytes()
        if not isinstance(json.loads(data), dict):
            raise ValueError(f"Deployed {RESEARCH_ARTIFACT_PATHS[name]} must be a JSON object")
        entries[name] = DeployedArtifactProvenance(
            path=RESEARCH_ARTIFACT_PATHS[name],
            sha256=hashlib.sha256(data).hexdigest(),
            bytes=len(data),
        )
    design_path = site / SAMPLE_DESIGN_PATH
    if design_path.is_file():
        design_bytes = design_path.read_bytes()
        study_bytes = (site / RESEARCH_ARTIFACT_PATHS["package_size_study"]).read_bytes()
        _check_sample_design(design_bytes, study_bytes)
        entries["package_size_sample_design"] = DeployedArtifactProvenance(
            path=SAMPLE_DESIGN_PATH,
            sha256=hashlib.sha256(design_bytes).hexdigest(),
            bytes=len(design_bytes),
        )
    combined_path = site / COMBINED_PRECISION_PATH
    if combined_path.is_file():
        combined_bytes = combined_path.read_bytes()
        if not isinstance(json.loads(combined_bytes), dict):
            raise ValueError(f"Deployed {COMBINED_PRECISION_PATH} must be a JSON object")
        entries["package_size_precision_combined"] = DeployedArtifactProvenance(
            path=COMBINED_PRECISION_PATH,
            sha256=hashlib.sha256(combined_bytes).hexdigest(),
            bytes=len(combined_bytes),
        )
    return ResearchProvenance(**entries)


def _verify_research_provenance(manifest: ReleaseManifest, site: Path) -> None:
    """A recorded research digest must match the bytes deployed under the same path."""
    recorded_distribution = manifest.forecast_distribution
    if recorded_distribution is not None:
        if recorded_distribution.path != FORECAST_DISTRIBUTION_PATH:
            raise ValueError(
                f"Release manifest forecast_distribution path must be {FORECAST_DISTRIBUTION_PATH}"
            )
        deployed_distribution = site / recorded_distribution.path
        if not deployed_distribution.is_file():
            raise ValueError(f"Deployed {recorded_distribution.path} missing for release manifest")
        distribution_bytes = deployed_distribution.read_bytes()
        if (
            hashlib.sha256(distribution_bytes).hexdigest() != recorded_distribution.sha256
            or len(distribution_bytes) != recorded_distribution.bytes
        ):
            raise ValueError("Release manifest forecast_distribution does not match deployed bytes")
        _check_forecast_distribution(
            distribution_bytes, manifest.snapshot.generated_at, manifest.collection.state_sha256
        )
    if manifest.research is None:
        return
    recorded_design = manifest.research.package_size_sample_design
    if recorded_design is not None:
        if recorded_design.path != SAMPLE_DESIGN_PATH:
            raise ValueError(
                f"Release manifest package_size_sample_design path must be {SAMPLE_DESIGN_PATH}"
            )
        deployed_design = site / recorded_design.path
        study_file = site / RESEARCH_ARTIFACT_PATHS["package_size_study"]
        if not deployed_design.is_file() or not study_file.is_file():
            raise ValueError(f"Deployed {recorded_design.path} missing for release manifest")
        design_bytes = deployed_design.read_bytes()
        if (
            hashlib.sha256(design_bytes).hexdigest() != recorded_design.sha256
            or len(design_bytes) != recorded_design.bytes
        ):
            raise ValueError(
                "Release manifest package_size_sample_design does not match deployed bytes"
            )
        _check_sample_design(design_bytes, study_file.read_bytes())
    recorded_combined = manifest.research.package_size_precision_combined
    if recorded_combined is not None:
        if recorded_combined.path != COMBINED_PRECISION_PATH:
            raise ValueError(
                "Release manifest package_size_precision_combined path must be "
                f"{COMBINED_PRECISION_PATH}"
            )
        deployed_combined = site / recorded_combined.path
        if not deployed_combined.is_file():
            raise ValueError(f"Deployed {recorded_combined.path} missing for release manifest")
        combined_bytes = deployed_combined.read_bytes()
        if (
            hashlib.sha256(combined_bytes).hexdigest() != recorded_combined.sha256
            or len(combined_bytes) != recorded_combined.bytes
        ):
            raise ValueError(
                "Release manifest package_size_precision_combined does not match deployed bytes"
            )
    for name, expected_path in RESEARCH_ARTIFACT_PATHS.items():
        recorded = getattr(manifest.research, name)
        if recorded.path != expected_path:
            raise ValueError(f"Release manifest {name} path must be {expected_path}")
        deployed = site / recorded.path
        if not deployed.is_file():
            raise ValueError(f"Deployed {recorded.path} missing for release manifest")
        data = deployed.read_bytes()
        if hashlib.sha256(data).hexdigest() != recorded.sha256 or len(data) != recorded.bytes:
            raise ValueError(f"Release manifest {name} does not match deployed bytes")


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
    quantity_evidence: QuantityEvidenceProvenance | None = None
    matching_queue: MatchingQueueProvenance | None = None
    research: ResearchProvenance | None = None
    forecast_distribution: DeployedArtifactProvenance | None = None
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


def verify_exported_matching_queue(
    queue_output: Path,
    *,
    deployed_path: Path,
    expected_state_sha256: str | None = None,
    bundle_path: Path | None = None,
    now: datetime | None = None,
) -> MatchingQueueProvenance:
    """Validate exported matching queue bytes, provenance, and expiry for static release."""
    if not queue_output.is_file():
        raise ValueError(f"Exported matching queue missing: {queue_output}")
    if not deployed_path.is_file():
        raise ValueError(f"Deployed matching queue missing in site output: {deployed_path}")
    exported_bytes = queue_output.read_bytes()
    deployed_bytes = deployed_path.read_bytes()
    if exported_bytes != deployed_bytes:
        raise ValueError("Deployed matching-queue.json bytes differ from exported queue output")

    try:
        raw_obj = json.loads(deployed_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Matching queue is not valid UTF-8 JSON: {exc}") from exc
    if not isinstance(raw_obj, dict):
        raise ValueError("Matching queue JSON root must be an object")

    sha = hashlib.sha256(deployed_bytes).hexdigest()
    if raw_obj.get("availability") == "unavailable":
        unavail = QueueUnavailablePayload.model_validate(raw_obj)
        return MatchingQueueProvenance(
            availability="unavailable",
            sha256=sha,
            bytes=len(deployed_bytes),
            cohort=unavail.cohort,
            generated_at=unavail.generated_at,
            unavailable_reason=unavail.reason,
        )

    artifact = MatchingQueueArtifact.model_validate(raw_obj)
    required_provenance = (
        artifact.capture_id,
        artifact.capture_sha256,
        artifact.bundle_id,
        artifact.bundle_sha256,
        artifact.model_parameters_sha256,
        artifact.feature_version,
        artifact.feature_schema_sha256,
        artifact.feature_implementation_sha256,
        artifact.score_kind,
        artifact.threshold_scale,
    )
    if any(val is None for val in required_provenance):
        raise ValueError(
            "Published ready matching-queue.json is missing required capture or bundle provenance"
        )
    if (
        artifact.score_kind != "uncalibrated_logistic_score"
        or artifact.threshold_scale != "uncalibrated_logistic_score"
    ):
        raise ValueError("Published matching queue must declare uncalibrated_logistic_score scale")
    if artifact.probability_calibrated:
        raise ValueError("Published matching queue cannot declare calibrated probabilities")

    now_utc = (now or datetime.now(UTC)).astimezone(UTC)
    if artifact.generated_at.astimezone(UTC) > now_utc + timedelta(minutes=5):
        raise ValueError("Published matching queue generated_at is in the future")
    if now_utc >= artifact.expires_at.astimezone(UTC):
        raise ValueError("Published matching queue is already expired")

    if expected_state_sha256 and artifact.source_state_sha256 != expected_state_sha256.lower():
        raise ValueError(
            "Published matching queue source_state_sha256 does not match collection state"
        )

    if bundle_path is not None:
        try:
            verified = load_and_verify_frozen_bundle(
                bundle_path,
                expected_bundle_sha256=artifact.bundle_sha256,
                expected_model_parameters_sha256=artifact.model_parameters_sha256,
                expected_model_version=artifact.model_version,
                expected_cohort=artifact.cohort,
            )
        except FrozenScoringError as exc:
            raise ValueError(f"Published matching queue bundle verification failed: {exc}") from exc
        if verified.bundle.bundle_id != artifact.bundle_id:
            raise ValueError("Published matching queue bundle_id differs from verified bundle")
        if verified.bundle.feature_schema_sha256 != artifact.feature_schema_sha256:
            raise ValueError("Published matching queue feature_schema_sha256 differs from bundle")
        if (
            verified.bundle.provenance.feature_implementation_sha256
            != artifact.feature_implementation_sha256
        ):
            raise ValueError(
                "Published matching queue feature_implementation_sha256 differs from bundle"
            )

    return MatchingQueueProvenance(
        availability="ready",
        sha256=sha,
        bytes=len(deployed_bytes),
        cohort=artifact.cohort,
        capture_id=artifact.capture_id,
        capture_sha256=artifact.capture_sha256,
        source_state_sha256=artifact.source_state_sha256,
        bundle_id=artifact.bundle_id,
        bundle_sha256=artifact.bundle_sha256,
        model_parameters_sha256=artifact.model_parameters_sha256,
        feature_schema_sha256=artifact.feature_schema_sha256,
        feature_implementation_sha256=artifact.feature_implementation_sha256,
        model_version=artifact.model_version,
        score_kind=artifact.score_kind,
        threshold_scale=artifact.threshold_scale,
        gate_status=artifact.gate_status,
        probability_calibrated=artifact.probability_calibrated,
        generated_at=artifact.generated_at,
        expires_at=artifact.expires_at,
        item_count=len(artifact.items),
    )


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
    evidence_output: Path | None = None,
    evidence_registry: Path = DEFAULT_REGISTRY_PATH,
    queue_output: Path | None = None,
    queue_bundle: Path | None = None,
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
    evidence_provenance: QuantityEvidenceProvenance | None = None
    if evidence_output is not None:
        deployed_evidence = site / "data/quantity-evidence.json"
        artifact = verify_exported_quantity_evidence(
            evidence_output,
            registry_path=evidence_registry,
            deployed_path=deployed_evidence,
            snapshot_path=snapshot,
        )
        ev_bytes = deployed_evidence.read_bytes()
        matched_count = int((artifact.get("matching") or {}).get("matched_series_count", 0))
        evidence_provenance = QuantityEvidenceProvenance(
            sha256=hashlib.sha256(ev_bytes).hexdigest(),
            bytes=len(ev_bytes),
            registry_sha256=str(artifact["registry_sha256"]),
            case_count=int(artifact["case_count"]),
            matched_series_count=matched_count,
        )

    queue_provenance: MatchingQueueProvenance | None = None
    if queue_output is not None:
        deployed_queue = site / "matching-queue.json"
        queue_provenance = verify_exported_matching_queue(
            queue_output,
            deployed_path=deployed_queue,
            expected_state_sha256=clean_state_sha,
            bundle_path=queue_bundle,
            now=published_at,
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
        quantity_evidence=evidence_provenance,
        matching_queue=queue_provenance,
        research=_research_provenance(site),
        forecast_distribution=_forecast_distribution_provenance(
            site, catalog.generated_at, clean_state_sha
        ),
        routes_verified=[route or "/" for route in PUBLIC_ROUTES],
    )


def write_release_manifest(manifest_path: Path, manifest: ReleaseManifest, site: Path) -> None:
    """Atomically write the release manifest and verify it matches deployed snapshot bytes."""
    if manifest_path.suffix.lower() in {".db", ".sqlite", ".sqlite3"}:
        raise ValueError("Release manifest must not overwrite a SQLite database")
    if manifest_path.resolve() == DEFAULT_REGISTRY_PATH.resolve():
        raise ValueError("Release manifest must not overwrite the quantity evidence registry")
    deployed_snapshot = site / "data/open-prices.json"
    if manifest_path.resolve() == deployed_snapshot.resolve():
        raise ValueError("Release manifest path must differ from deployed snapshot")
    deployed_sha = hashlib.sha256(deployed_snapshot.read_bytes()).hexdigest()
    if manifest.snapshot.sha256 != deployed_sha:
        raise ValueError("Release manifest snapshot digest does not match deployed bytes")
    if manifest.quantity_evidence is not None:
        if manifest.quantity_evidence.path != "data/quantity-evidence.json":
            raise ValueError("Unexpected quantity evidence path")
        deployed_ev = site / manifest.quantity_evidence.path
        if manifest_path.resolve() == deployed_ev.resolve():
            raise ValueError("Release manifest path must differ from deployed quantity evidence")
        if not deployed_ev.is_file():
            raise ValueError("Deployed quantity-evidence artifact missing for release manifest")
        ev_sha = hashlib.sha256(deployed_ev.read_bytes()).hexdigest()
        if manifest.quantity_evidence.sha256 != ev_sha:
            raise ValueError(
                "Release manifest quantity_evidence digest does not match deployed bytes"
            )
    if manifest.matching_queue is not None:
        if manifest.matching_queue.path != "matching-queue.json":
            raise ValueError("Unexpected matching queue path")
        deployed_q = site / manifest.matching_queue.path
        if manifest_path.resolve() == deployed_q.resolve():
            raise ValueError("Release manifest path must differ from deployed matching queue")
        if not deployed_q.is_file():
            raise ValueError("Deployed matching-queue.json missing for release manifest")
        q_sha = hashlib.sha256(deployed_q.read_bytes()).hexdigest()
        if manifest.matching_queue.sha256 != q_sha:
            raise ValueError(
                "Release manifest matching_queue digest does not match deployed bytes"
            )
    _verify_research_provenance(manifest, site)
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
    _verify_research_provenance(manifest, site)
    if manifest.quantity_evidence is not None:
        if manifest.quantity_evidence.path != "data/quantity-evidence.json":
            raise ValueError(
                "Release manifest quantity_evidence path must be data/quantity-evidence.json"
            )
        deployed_ev = site / manifest.quantity_evidence.path
        if not deployed_ev.is_file():
            raise ValueError("Deployed quantity-evidence artifact missing for manifest")
        ev_bytes = deployed_ev.read_bytes()
        if hashlib.sha256(ev_bytes).hexdigest() != manifest.quantity_evidence.sha256:
            raise ValueError(
                "Release manifest quantity_evidence sha256 does not match deployed bytes"
            )
        if len(ev_bytes) != manifest.quantity_evidence.bytes:
            raise ValueError(
                "Release manifest quantity_evidence byte length does not match deployed bytes"
            )
        artifact = json.loads(ev_bytes)
        if (
            not isinstance(artifact, dict)
            or artifact.get("is_synthetic") is not False
            or artifact.get("registry_sha256") != manifest.quantity_evidence.registry_sha256
            or artifact.get("snapshot_sha256") != manifest.snapshot.sha256
            or artifact.get("case_count") != manifest.quantity_evidence.case_count
            or (artifact.get("matching") or {}).get("matched_series_count")
            != manifest.quantity_evidence.matched_series_count
        ):
            raise ValueError("Release manifest quantity evidence provenance is inconsistent")
    if manifest.matching_queue is not None:
        if manifest.matching_queue.path != "matching-queue.json":
            raise ValueError("Release manifest matching_queue path must be matching-queue.json")
        deployed_q = site / manifest.matching_queue.path
        if not deployed_q.is_file():
            raise ValueError("Deployed matching-queue.json missing for manifest")
        q_bytes = deployed_q.read_bytes()
        if hashlib.sha256(q_bytes).hexdigest() != manifest.matching_queue.sha256:
            raise ValueError("Release manifest matching_queue sha256 does not match deployed bytes")
        if len(q_bytes) != manifest.matching_queue.bytes:
            raise ValueError(
                "Release manifest matching_queue byte length does not match deployed bytes"
            )
        verified_q = verify_exported_matching_queue(
            deployed_q,
            deployed_path=deployed_q,
            expected_state_sha256=manifest.collection.state_sha256,
        )
        if verified_q.availability != manifest.matching_queue.availability:
            raise ValueError("Release manifest matching_queue availability is inconsistent")
        if verified_q.availability == "ready" and (
            verified_q.bundle_sha256 != manifest.matching_queue.bundle_sha256
            or verified_q.capture_sha256 != manifest.matching_queue.capture_sha256
            or verified_q.source_state_sha256 != manifest.matching_queue.source_state_sha256
            or verified_q.item_count != manifest.matching_queue.item_count
        ):
            raise ValueError("Release manifest matching_queue provenance is inconsistent")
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
    parser.add_argument("--evidence-output", type=Path, default=None)
    parser.add_argument("--evidence-registry", type=Path, default=DEFAULT_REGISTRY_PATH)
    parser.add_argument("--queue-output", type=Path, default=None)
    parser.add_argument("--queue-bundle", type=Path, default=None)
    parser.add_argument("--require-traceability", action="store_true")
    args = parser.parse_args()
    if args.manifest is not None and args.manifest.resolve() in {
        path.resolve()
        for path in (
            args.snapshot,
            args.evidence_registry,
            args.evidence_output,
            args.queue_output,
            args.queue_bundle,
        )
        if path is not None
    }:
        raise ValueError("Release manifest output must differ from all source inputs")

    if (
        args.manifest is not None
        or args.require_traceability
        or args.evidence_output is not None
        or args.queue_output is not None
    ):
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
            evidence_output=args.evidence_output,
            evidence_registry=args.evidence_registry,
            queue_output=args.queue_output,
            queue_bundle=args.queue_bundle,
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
