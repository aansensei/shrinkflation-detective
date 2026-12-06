"""Canonical quantity-evidence contract, golden parity, conservative matching, and export gates."""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest

from services.ingestion.quantity_evidence import (
    DEFAULT_REGISTRY_PATH,
    QuantityEvidenceError,
    evaluate_case,
    export_quantity_evidence,
    load_and_validate_registry,
    match_evidence_to_histories,
    validate_registry_payload,
    verify_exported_quantity_evidence,
)

GOLDEN_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "quantity_evidence_golden.json"


def _golden_payload() -> dict:
    return json.loads(GOLDEN_FIXTURES.read_text(encoding="utf-8"))


def test_canonical_registry_preserves_six_cases_and_blocks_unconfirmed_joins() -> None:
    validated = load_and_validate_registry(DEFAULT_REGISTRY_PATH)
    assert validated["schema_version"] == 1
    assert validated["is_synthetic"] is False
    assert validated["case_count"] == 6
    assert validated["historical_ready_count"] == 6
    assert validated["exact_join_eligible_count"] == 0
    assert all(c["source"]["available_at"] is None for c in validated["cases"])
    assert len(validated["registry_sha256"]) == 64

    by_id = {c["id"]: c for c in validated["cases"]}
    assert set(by_id) == {
        "doritos-2019",
        "pgtips-2024",
        "sunpat-2024",
        "mcvities-2019",
        "morrisons-2024",
        "ecover-2019",
    }

    # Year-only periods stay year precision (never converted to January 1).
    assert by_id["sunpat-2024"]["before"]["observed_period"] == {
        "precision": "year",
        "value": "2021",
    }
    assert by_id["sunpat-2024"]["after"]["observed_period"] == {
        "precision": "year",
        "value": "2024",
    }
    assert by_id["sunpat-2024"]["source"]["published"] == {"precision": "month", "value": "2024-05"}

    # Unknown retailer stays null and blocks exact observation join.
    assert by_id["ecover-2019"]["product"]["retailer"] is None
    assert (
        "unknown_retailer"
        in by_id["ecover-2019"]["eligibility"]["exact_observation_join"]["reasons"]
    )


def test_shared_golden_fixtures_match_exact_unrounded_decimal_expectations() -> None:
    golden = _golden_payload()
    validated = validate_registry_payload(golden)
    by_id = {c["id"]: c for c in validated["cases"]}

    for raw in golden["cases"]:
        cid = raw["id"]
        exp = raw["expected"]
        ev = by_id[cid]
        hist = ev["eligibility"]["historical_comparison"]
        join = ev["eligibility"]["exact_observation_join"]
        assert hist["status"] == exp["historical_status"], cid
        assert join["status"] == exp["exact_join_status"], cid
        if "exact_join_reasons" in exp:
            assert join["reasons"] == exp["exact_join_reasons"], cid
        if "historical_reasons" in exp:
            assert hist["reasons"] == exp["historical_reasons"], cid
        if hist["status"] == "ready":
            assert hist["dimension"] == exp["dimension"], cid
            for field in ("shelf_price_change_pct", "quantity_change_pct", "unit_cost_change_pct"):
                actual = Decimal(hist[field])
                expected = Decimal(exp[field])
                assert abs(actual - expected) < Decimal("1e-8"), (
                    f"{cid}.{field}: {actual} vs {expected}"
                )


def test_rejects_malformed_evidence_urls_and_temporal_contradictions() -> None:
    golden = _golden_payload()
    base_case = copy.deepcopy(golden["cases"][0])

    # Duplicate ID rejected.
    dup_payload = copy.deepcopy(golden)
    dup_payload["cases"].append(copy.deepcopy(base_case))
    with pytest.raises(QuantityEvidenceError, match="Duplicate"):
        validate_registry_payload(dup_payload)

    bad_mutations = [
        lambda c: c["before"].update({"quantity": True}),
        lambda c: c["before"].update({"quantity": "0"}),
        lambda c: c["before"].update({"quantity": "-5"}),
        lambda c: c["before"].update({"quantity": "NaN"}),
        lambda c: c["before"].update({"price": False}),
        lambda c: c["before"].update({"price": "0"}),
        lambda c: c["before"].update({"packs": 0}),
        lambda c: c["before"].update({"packs": True}),
        lambda c: c["before"].update({"unit": "count", "quantity": "2.5"}),
        lambda c: c["before"].update(
            {"observed_period": {"precision": "exact_date", "value": "2026-02-30"}}
        ),
        lambda c: c["before"].update(
            {"observed_period": {"precision": "year", "value": "2026-01-01"}}
        ),
        lambda c: c["before"].update(
            {"observed_period": {"precision": "unknown", "value": "2026"}}
        ),
        lambda c: c["after"].update(
            {"observed_period": {"precision": "exact_date", "value": "2026-01-15"}}
        ),
        lambda c: c["source"].update({"url": "javascript:alert(1)"}),
        lambda c: c["source"].update({"url": "http://example.org/insecure"}),
        lambda c: c["source"].update({"available_at": "2026-04-01T12:00:00"}),
        lambda c: c["product"].update({"barcode": None, "barcode_confirmed": True}),
        lambda c: c["product"].update({"retailer": "Asda", "retailer_scope": "unknown_retailer"}),
        lambda c: c["before"].update({"price": "4.99", "currency": None}),
    ]
    for mutate in bad_mutations:
        broken = copy.deepcopy(base_case)
        mutate(broken)
        with pytest.raises(QuantityEvidenceError):
            evaluate_case(broken)


def test_conservative_matching_positive_fixture_conflicts_dedup_and_synthetic_guard(
    tmp_path: Path,
) -> None:
    golden = _golden_payload()
    validated_synth = validate_registry_payload(golden)

    # Synthetic fixtures must never match real histories without explicit allow_synthetic=True.
    with pytest.raises(QuantityEvidenceError, match="Synthetic"):
        match_evidence_to_histories(validated_synth, [], allow_synthetic=False)

    series = [
        # Match requires the complete identity and both dated prices.
        {
            "id": "series-match",
            "barcode": "0012345678905",
            "store": "pinecrest market",
            "currency": "USD",
            "points": [
                {"observed_at": "2026-01-15", "price": "4.99"},
                {"observed_at": "2026-03-15", "price": "4.99"},
            ],
        },
        # Different store: must NOT match.
        {
            "id": "series-wrong-store",
            "barcode": "0012345678905",
            "store": "Other Market",
            "currency": "USD",
            "points": [
                {"observed_at": "2026-01-15", "price": "4.99"},
                {"observed_at": "2026-03-15", "price": "4.99"},
            ],
        },
        # Missing leading zero in barcode: must NOT match.
        {
            "id": "series-stripped-zero",
            "barcode": "12345678905",
            "store": "Pinecrest Market",
            "currency": "USD",
            "points": [
                {"observed_at": "2026-01-15", "price": "4.99"},
                {"observed_at": "2026-03-15", "price": "4.99"},
            ],
        },
        # Missing exact after_date: must NOT match.
        {
            "id": "series-missing-date",
            "barcode": "0012345678905",
            "store": "Pinecrest Market",
            "currency": "USD",
            "points": [
                {"observed_at": "2026-01-15", "price": "4.99"},
                {"observed_at": "2026-03-20", "price": "4.99"},
            ],
        },
    ]

    for item in series:
        item.update(country="US", location_id=101, price_basis="package")

    report = match_evidence_to_histories(validated_synth, series, allow_synthetic=True)
    assert report["matched_series_count"] == 1
    assert report["unmatched_series_count"] == 3
    assert report["conflict_count"] == 0
    assert report["matched_series"][0]["series_id"] == "series-match"
    assert report["matched_series"][0]["case_id"] == "fixture-oz-unchanged-price"

    # Conflicting quantity evidence on same (series, date) must be flagged and excluded.
    conflict_payload = copy.deepcopy(golden)
    conflicting_case = copy.deepcopy(golden["cases"][0])
    conflicting_case["id"] = "fixture-oz-conflict"
    conflicting_case["after"]["quantity"] = "9.0"
    conflict_payload["cases"].append(conflicting_case)
    conflict_report = match_evidence_to_histories(
        validate_registry_payload(conflict_payload), series, allow_synthetic=True
    )
    assert conflict_report["matched_series_count"] == 0
    assert conflict_report["conflict_count"] == 1
    assert conflict_report["conflicts"][0]["series_id"] == "series-match"

    # Identical replayed evidence under a second case ID deduplicates deterministically.
    replay_payload = copy.deepcopy(golden)
    replayed_case = copy.deepcopy(golden["cases"][0])
    replayed_case["id"] = "fixture-oz-replay"
    replay_payload["cases"].append(replayed_case)
    replay_report = match_evidence_to_histories(
        validate_registry_payload(replay_payload), series, allow_synthetic=True
    )
    assert replay_report["conflict_count"] == 0
    assert replay_report["matched_series_count"] == 1


def test_export_and_verify_reject_path_aliasing_and_substituted_artifacts(tmp_path: Path) -> None:
    exported = tmp_path / "quantity-evidence.json"
    deployed = tmp_path / "site" / "data" / "quantity-evidence.json"
    deployed.parent.mkdir(parents=True)

    # Cannot overwrite source registry or SQLite file.
    with pytest.raises(QuantityEvidenceError, match="must differ"):
        export_quantity_evidence(
            registry_path=DEFAULT_REGISTRY_PATH, output_path=DEFAULT_REGISTRY_PATH
        )
    with pytest.raises(QuantityEvidenceError, match="SQLite"):
        export_quantity_evidence(
            registry_path=DEFAULT_REGISTRY_PATH, output_path=tmp_path / "state.sqlite3"
        )

    artifact = export_quantity_evidence(registry_path=DEFAULT_REGISTRY_PATH, output_path=exported)
    deployed.write_bytes(exported.read_bytes())
    verified = verify_exported_quantity_evidence(
        exported, registry_path=DEFAULT_REGISTRY_PATH, deployed_path=deployed
    )
    assert verified["registry_sha256"] == artifact["registry_sha256"]

    # Substituted deployed bytes must fail verification.
    deployed.write_text('{"tampered": true}', encoding="utf-8")
    with pytest.raises(QuantityEvidenceError, match="does not match exported bytes"):
        verify_exported_quantity_evidence(
            exported, registry_path=DEFAULT_REGISTRY_PATH, deployed_path=deployed
        )

    # Mismatched registry SHA must fail verification.
    tampered = json.loads(exported.read_text(encoding="utf-8"))
    tampered["registry_sha256"] = "0" * 64
    exported.write_text(json.dumps(tampered), encoding="utf-8")
    deployed.write_bytes(exported.read_bytes())
    with pytest.raises(QuantityEvidenceError, match="registry_sha256"):
        verify_exported_quantity_evidence(
            exported, registry_path=DEFAULT_REGISTRY_PATH, deployed_path=deployed
        )


@pytest.mark.parametrize("change", ["case", "matching", "snapshot"])
def test_evidence_verification_recomputes_facts_and_snapshot_binding(tmp_path, change):
    snapshot = tmp_path / "prices.json"
    snapshot.write_text('{"history":{"series":[]}}', encoding="utf-8")
    exported = tmp_path / "evidence.json"
    artifact = export_quantity_evidence(output_path=exported, snapshot_path=snapshot)
    if change == "case":
        artifact["cases"][0]["after"]["quantity"] = "99999"
    elif change == "matching":
        artifact["matching"]["matched_series_count"] = 100
    else:
        snapshot.write_text('{"history":{"series":[]},"changed":true}', encoding="utf-8")
    exported.write_text(json.dumps(artifact), encoding="utf-8")
    with pytest.raises(QuantityEvidenceError, match="differs"):
        verify_exported_quantity_evidence(exported, snapshot_path=snapshot)


def _matching_series():
    return {
        "id": "series-positive",
        "barcode": "0012345678905",
        "store": "Pinecrest Market",
        "currency": "USD",
        "country": "US",
        "location_id": 101,
        "price_basis": "package",
        "points": [
            {"observed_at": "2026-01-15", "price": "4.99"},
            {"observed_at": "2026-03-15", "price": "4.99"},
        ],
    }


@pytest.mark.parametrize("mismatch", ["market", "location", "basis", "price", "same_day"])
def test_exact_match_rejects_incompatible_observation_scope(mismatch):
    series = _matching_series()
    if mismatch == "market":
        series["country"] = "CA"
    elif mismatch == "location":
        series["location_id"] = 102
    elif mismatch == "basis":
        series["price_basis"] = "kg"
    elif mismatch == "price":
        series["points"][0]["price"] = "100.00"
    else:
        series["points"].append({"observed_at": "2026-01-15", "price": "5.49"})
    result = match_evidence_to_histories(
        validate_registry_payload(_golden_payload()), [series], allow_synthetic=True
    )
    assert result["matched_series_count"] == 0


def test_public_evidence_excludes_unreviewed_and_synthetic_inputs(tmp_path):
    raw = _golden_payload()
    raw["is_synthetic"] = False
    validated = validate_registry_payload(raw)
    assert validated["exact_join_eligible_count"] == 0
    assert (
        "unreviewed_evidence"
        in validated["cases"][0]["eligibility"]["exact_observation_join"]["reasons"]
    )
    source = tmp_path / "synthetic.json"
    source.write_text(json.dumps(_golden_payload()), encoding="utf-8")
    target = tmp_path / "public.json"
    with pytest.raises(QuantityEvidenceError, match="Synthetic"):
        export_quantity_evidence(registry_path=source, output_path=target)
    assert not target.exists()


@pytest.mark.parametrize("value", ["0x10", "1_000", "1e10000", "1e-10000"])
def test_evidence_requires_shared_representable_decimal_inputs(value):
    raw = copy.deepcopy(_golden_payload()["cases"][0])
    raw["before"]["quantity"] = value
    with pytest.raises(QuantityEvidenceError):
        evaluate_case(raw)
