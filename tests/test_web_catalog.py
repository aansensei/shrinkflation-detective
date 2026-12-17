"""Public snapshots preserve observation facts without historical quantity guesses."""

import gzip
import hashlib
import json
from datetime import UTC, datetime

import pytest

from services.ingestion.open_prices import BASE_URL, OpenPricesLedger
from services.ingestion.web_catalog import (
    build_catalog,
    write_catalog,
    write_feasibility_distribution,
)

NOW = datetime(2026, 12, 4, tzinfo=UTC)


def state(tmp_path, *, defective=False, label=None):
    path = tmp_path / "state.sqlite3"
    ledger = OpenPricesLedger(path)
    records = {
        "products": [
            {
                "id": 10,
                "code": "00123",
                "product_name": "Northvale Oats \U0001f36b",
                "brands": "Northvale",
                "quantity": "500 g",
            }
        ],
        "locations": [
            {"id": 20, "osm_address_country_code": "US", "osm_name": "Pinecrest Market"},
            {"id": 21, "osm_address_country_code": "FR", "osm_name": "Lakeview Mart"},
        ],
        "prices": [
            dict(
                id=i,
                type="PRODUCT",
                product_id=10,
                product_code="00123",
                location_id=location,
                price=str(i),
                currency=currency,
                date=day,
                price_per=basis,
                contributor="private-field",
                proof_id=100,
            )
            for i, location, currency, day, basis in [
                (1, 20, "USD", "2026-11-01", None),
                (2, 20, "USD", "2026-12-01", None),
                (3, 21, "EUR", "2026-12-02", "KILOGRAM"),
                (4, 20, "USD", "2026-12-05", None),
            ]
        ],
    }
    if defective:
        valid = records["prices"][1]
        records["prices"].extend(
            [
                {**valid, "id": 5, "price": "0"},
                {**valid, "id": 6, "duplicate_of": 2},
                {**valid, "id": 7, "currency": "usd"},
            ]
        )
    if label:
        kind, field, text = label
        # the price override targets the single French observation, the others target the first row
        records[kind][2 if kind == "prices" else 0][field] = text
    for kind, rows in records.items():
        export = tmp_path / f"{kind}.jsonl.gz"
        export.write_bytes(gzip.compress(b"\n".join(json.dumps(row).encode() for row in rows)))
        ledger.import_export(
            {
                "kind": kind,
                "path": str(export),
                "sha256": hashlib.sha256(export.read_bytes()).hexdigest(),
                "downloaded_at": NOW.isoformat(),
                "license": "ODbL-1.0",
                "url": f"{BASE_URL}/{kind}.jsonl.gz",
            }
        )
    ledger.close()
    return path


def test_country_cap_keeps_recent_real_observations_and_source_bytes(tmp_path):
    source = state(tmp_path)
    before = source.read_bytes()
    catalog = build_catalog(source, NOW, per_country=1, limit=2)
    assert [row.id for row in catalog.observations] == [3, 2]
    assert catalog.eligible_observations == 3 and catalog.source_observations == 4
    assert catalog.is_sample is False and catalog.license == "ODbL-1.0"
    assert catalog.observations[1].barcode == "00123"
    assert catalog.observations[1].name == "Northvale Oats"
    assert source.read_bytes() == before


def test_package_metadata_is_not_used_as_historical_quantity(tmp_path):
    catalog = build_catalog(state(tmp_path), NOW)
    package = next(row for row in catalog.observations if row.id == 2)
    normalized = next(row for row in catalog.observations if row.id == 3)
    assert package.price_basis == "package" and package.unit_price is None
    assert normalized.base_unit == "g" and str(normalized.unit_price) == "0.003"
    assert package.catalog_quantity == "500 g"
    assert "catalog_quantity" not in catalog.history.series[0].points[0].model_dump()


def test_public_file_contains_only_allowlisted_fields_and_reports_selection(tmp_path):
    output = tmp_path / "web" / "catalog.json"
    catalog = write_catalog(state(tmp_path), output, NOW, per_country=1, limit=2)
    document = output.read_text(encoding="utf-8")
    assert "contributor" not in document and "proof_id" not in document
    assert "private-field" not in document
    assert catalog.total_limit == 2 and catalog.per_country_limit == 1
    assert len(json.loads(document)["observations"]) == 2


def test_quality_and_availability_exclusions_are_preserved(tmp_path):
    source = state(tmp_path, defective=True)
    catalog = build_catalog(source, NOW)
    assert catalog.source_observations == 7
    assert {row.id for row in catalog.observations} == {1, 2, 3}
    earlier = build_catalog(source, datetime(2026, 12, 3, tzinfo=UTC))
    assert not earlier.observations and earlier.eligible_observations == 0


@pytest.mark.parametrize(
    "kind,field",
    [
        ("prices", "product_name"),
        ("products", "brands"),
        ("locations", "osm_name"),
        ("locations", "osm_address_city"),
    ],
)
def test_observations_with_an_email_address_in_a_label_are_not_published(tmp_path, kind, field):
    address = "shopper" + "@" + "example.com"
    catalog = build_catalog(state(tmp_path, label=(kind, field, f"Oats {address}")), NOW)
    assert address not in catalog.model_dump_json()
    expected = {"prices": {1, 2}, "products": set(), "locations": {3}}[kind]
    assert {row.id for row in catalog.observations} == expected
    assert catalog.eligible_observations == len(expected)


def test_export_rejects_overwriting_its_input_archive(tmp_path):
    source = state(tmp_path)
    before = source.read_bytes()
    with pytest.raises(ValueError, match="differ from the source"):
        write_catalog(source, source, NOW)
    assert source.read_bytes() == before


@pytest.mark.parametrize(
    "host",
    [
        "images.openfoodfacts.org",
        "images.openbeautyfacts.org",
        "images.openpetfoodfacts.org",
        "images.openproductsfacts.org",
    ],
)
def test_public_product_photos_use_the_source_cdn(tmp_path, host):
    url = f"https://{host}/images/products/00123/front.400.jpg"
    catalog = build_catalog(state(tmp_path, label=("products", "image_url", url)), NOW)
    assert all(row.image_url == url for row in catalog.observations)
    assert catalog.history.series[0].image_url == url


@pytest.mark.parametrize(
    "url",
    [
        "https://untrusted.example/images/products/00123.jpg",
        "http://images.openfoodfacts.org/images/products/00123.jpg",
        "https://user:password@images.openfoodfacts.org/images/products/1.jpg",
        "https://images.openfoodfacts.org/images/products/1.jpg?token=private",
        "https://[broken",
    ],
)
def test_unsafe_photo_urls_are_not_published(tmp_path, url):
    catalog = build_catalog(state(tmp_path, label=("products", "image_url", url)), NOW)
    assert all(row.image_url is None for row in catalog.observations)


def test_legacy_image_backfill_uses_verified_cached_source_without_writing_archive(tmp_path):
    import sqlite3

    url = "https://images.openfoodfacts.org/images/products/00123/front.400.jpg"
    source = state(tmp_path, label=("products", "image_url", url))
    with sqlite3.connect(source) as db:
        row = json.loads(
            db.execute("SELECT payload FROM current_records WHERE kind='products'").fetchone()[0]
        )
        row.pop("image_url")
        db.execute("UPDATE current_records SET payload=? WHERE kind='products'", (json.dumps(row),))
    before = source.read_bytes()
    catalog = build_catalog(source, NOW)
    assert catalog.observations[0].image_url == url
    assert source.read_bytes() == before


def test_separate_photo_export_does_not_modify_price_or_package_evidence(tmp_path):
    source = state(tmp_path)
    photo = tmp_path / "photos.jsonl.gz"
    photo.write_bytes(
        gzip.compress(
            json.dumps(
                {
                    "id": 10,
                    "code": "00123",
                    "image_url": "https://images.openfoodfacts.org/images/products/00123/front.400.jpg",
                    "quantity": "999 oz",
                }
            ).encode()
        )
    )
    metadata = {
        "url": f"{BASE_URL}/products.jsonl.gz",
        "license": "ODbL-1.0",
        "downloaded_at": NOW.isoformat(),
        "path": str(photo),
        "sha256": hashlib.sha256(photo.read_bytes()).hexdigest(),
    }
    before = source.read_bytes()
    catalog = build_catalog(source, NOW, photo_metadata=metadata)
    assert all(row.image_url is not None for row in catalog.observations)
    assert all(row.catalog_quantity == "500 g" for row in catalog.observations)
    assert "999 oz" not in catalog.model_dump_json()
    assert source.read_bytes() == before
    metadata["sha256"] = "0" * 64
    assert all(
        row.image_url is None
        for row in build_catalog(source, NOW, photo_metadata=metadata).observations
    )

def test_catalog_distribution_uses_same_cutoff_and_readiness_counts(tmp_path):
    source = state(tmp_path)
    catalog = write_catalog(source, tmp_path / "catalog.json", NOW)
    output = tmp_path / "forecast-feasibility-distribution.json"
    write_feasibility_distribution(source, output, catalog)
    artifact = json.loads(output.read_text(encoding="utf-8"))
    assert artifact["as_of"] == NOW.isoformat()
    assert artifact["series"] == catalog.readiness.series
    assert artifact["unambiguous_series_dates"] == catalog.readiness.unambiguous_series_dates
    assert artifact["gap_pairs"] == 1
    assert artifact["median_gap_days"] == 30
    assert artifact["state_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="differ from the source"):
        write_feasibility_distribution(source, source, catalog)
