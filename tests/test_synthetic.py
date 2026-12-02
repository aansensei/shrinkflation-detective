"""Synthetic event visibility, provenance, parsing and detector acceptance checks."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from services.ml.synthetic.config import SyntheticConfig
from services.ml.synthetic.emit import canonical_json, write_dataset
from services.ml.synthetic.generator import PACKAGE_TEMPLATES, generate
from services.ml.synthetic.truth import evaluate_baseline
from services.streaming.unit_normalizer import normalize


def test_seed_reproduces_config_events_truth_and_files(tmp_path: Path) -> None:
    config = SyntheticConfig(seed=71, num_skus=20, days=40)
    first = generate(config)
    second = generate(SyntheticConfig(**config.model_dump()))
    assert first == second
    assert config.macro_series == SyntheticConfig(seed=71, days=40).macro_series
    assert config.macro_series != SyntheticConfig(seed=72, days=40).macro_series
    assert first.events != generate(SyntheticConfig(seed=72, num_skus=20, days=40)).events
    write_dataset(first, tmp_path / "first")
    write_dataset(second, tmp_path / "second")
    for path in (tmp_path / "first").iterdir():
        assert path.read_bytes() == (tmp_path / "second" / path.name).read_bytes()


@pytest.mark.parametrize(
    "settings",
    [
        {"num_skus": 0},
        {"days": 0},
        {"categories": ()},
        {"categories": ("snacks", "snacks")},
        {"categories": ("unlisted",)},
        {"shrinkflation_rate": 1.1},
        {"promo_rate": -0.1},
        {"fake_sale_rate": float("nan")},
        {"macro_shift_rate": float("inf")},
        {"days": 3, "macro_series": (0.1,)},
        {"days": 1, "macro_series": (-1.0,)},
        {"days": 1, "macro_series": (float("inf"),)},
    ],
)
def test_config_rejects_invalid_simulation_inputs(settings: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SyntheticConfig(**settings)


def test_custom_macro_series_is_retained_and_config_is_frozen() -> None:
    config = SyntheticConfig(days=3, macro_series=(0.0, 0.04, -0.02))
    assert config.macro_series == (0.0, 0.04, -0.02)
    with pytest.raises(ValidationError):
        config.seed = 2


def test_contract_is_labeled_and_sizes_parse_with_exact_multipacks() -> None:
    dataset = generate(SyntheticConfig(seed=5, num_skus=100, days=60))
    assert len(dataset.events) == 6000
    assert {profile.base_size for profile in dataset.profiles} == {
        "16 oz",
        "13.5 Fl Oz (Pack of 2)",
        "12 ct",
        "2 lb",
        "6 x 1.5 oz",
    }
    parsed = 0
    for event in dataset.events:
        assert event["is_synthetic"] is True
        assert event["region"] == event["retailer"] == "synthetic"
        assert event["brand"].startswith("Fictional ")
        assert datetime.fromisoformat(event["observed_at"]).utcoffset() == timedelta(0)
        assert event["shelf_price"] > 0
        if event["promo_price"] is not None:
            assert 0 < event["promo_price"] < event["shelf_price"]
        payload = {key: value for key, value in event.items() if key != "source_sha256"}
        assert (
            hashlib.sha256(canonical_json(payload).encode()).hexdigest() == event["source_sha256"]
        )
        measurement = normalize(event["weight_raw"], event["shelf_price"])
        parsed += measurement.weight_normalized is not None
    assert parsed / len(dataset.events) >= 0.99
    assert normalize("13.5 Fl Oz (Pack of 2)", None).weight_normalized == pytest.approx(798.4845)
    assert normalize("6 x 1.5 oz", None).weight_normalized == pytest.approx(255.1455)
    assert len(PACKAGE_TEMPLATES) == 5


def test_every_truth_event_has_matching_observable_evidence() -> None:
    config = SyntheticConfig(
        seed=18,
        num_skus=80,
        days=45,
        shrinkflation_rate=1,
        promo_rate=1,
        fake_sale_rate=1,
        macro_shift_rate=1,
    )
    dataset = generate(config)
    rows = {
        (event["external_sku"], datetime.fromisoformat(event["observed_at"]).date()): event
        for event in dataset.events
    }
    profiles = {profile.sku: profile for profile in dataset.profiles}
    assert {label.kind for label in dataset.truth} == {
        "shrinkflation",
        "promo",
        "fake_sale",
        "macro_shift",
    }
    for label in dataset.truth:
        current = rows[label.sku, label.date]
        assert label.is_synthetic and label.region == "synthetic"
        assert label.before_value != label.after_value
        if label.kind == "shrinkflation":
            previous = rows[label.sku, label.reference_date]
            assert normalize(previous["weight_raw"], None).weight_normalized == label.before_value
            assert normalize(current["weight_raw"], None).weight_normalized == label.after_value
            assert label.magnitude == pytest.approx(1 - label.after_value / label.before_value)
            assert label.magnitude > 0.01
        elif label.kind in {"promo", "fake_sale"}:
            assert current["shelf_price"] == label.before_value
            assert current["promo_price"] == label.after_value
            assert label.magnitude == pytest.approx(1 - label.after_value / label.before_value)
            if label.kind == "fake_sale":
                assert label.reference_price == rows[label.sku, label.reference_date]["shelf_price"]
                assert label.after_value >= label.reference_price
                assert label.setup_date is not None
                for offset in range(3):
                    raised = rows[label.sku, label.setup_date + timedelta(days=offset)]
                    assert raised["shelf_price"] > label.reference_price
                    assert raised["promo_price"] is None
        else:
            assert current["shelf_price"] == label.after_value
            assert label.magnitude == pytest.approx(label.after_value / label.before_value - 1)
            assert profiles[label.sku].macro_coefficient > 0
            assert label.reference_date == label.date


def test_size_changes_match_shrink_labels_exactly_and_never_increase() -> None:
    dataset = generate(SyntheticConfig(seed=81, num_skus=120, days=50))
    expected = {(label.sku, label.date) for label in dataset.truth if label.kind == "shrinkflation"}
    previous: dict[str, float] = {}
    observed = set()
    for event in dataset.events:
        sku = event["external_sku"]
        weight = normalize(event["weight_raw"], None).weight_normalized
        assert weight is not None
        if sku in previous:
            assert weight <= previous[sku]
            if weight < previous[sku]:
                observed.add((sku, datetime.fromisoformat(event["observed_at"]).date()))
        previous[sku] = weight
    assert observed == expected


def test_plain_shrink_baseline_recall_exceeds_acceptance_threshold() -> None:
    config = SyntheticConfig(
        seed=42,
        num_skus=150,
        days=90,
        shrinkflation_rate=1,
        promo_rate=0,
        fake_sale_rate=0,
        macro_shift_rate=0,
    )
    dataset = generate(config)
    diagnostics = evaluate_baseline(dataset.events, dataset.truth)
    assert diagnostics.is_synthetic
    assert diagnostics.true_positives > 0
    assert diagnostics.recall is not None and diagnostics.recall >= 0.9
    assert diagnostics.precision == 1
    assert diagnostics.parse_rate == 1


def test_mixed_corpus_explains_discount_related_misses() -> None:
    dataset = generate(
        SyntheticConfig(
            seed=42,
            num_skus=100,
            days=14,
            shrinkflation_rate=1,
            promo_rate=1,
            fake_sale_rate=1,
            macro_shift_rate=0,
        )
    )
    diagnostics = evaluate_baseline(dataset.events, dataset.truth)
    assert diagnostics.false_negatives > 0
    assert diagnostics.precision == 1
    assert all(miss["reason"] == "price_fell_more_than_one_percent" for miss in diagnostics.misses)


def test_miss_reason_uses_exact_price_threshold() -> None:
    dataset = generate(
        SyntheticConfig(
            num_skus=1,
            days=2,
            shrinkflation_rate=1,
            promo_rate=0,
            fake_sale_rate=0,
            macro_shift_rate=0,
        )
    )
    dataset.events[0]["shelf_price"] = 10000.0
    dataset.events[1]["shelf_price"] = 9899.99
    diagnostics = evaluate_baseline(dataset.events, dataset.truth)
    assert diagnostics.false_negatives == 1
    assert diagnostics.misses[0]["reason"] == "price_fell_more_than_one_percent"


def test_macro_and_holiday_components_have_measurable_price_effects() -> None:
    config = SyntheticConfig(
        seed=12,
        num_skus=5,
        days=8,
        start_date=date(2026, 7, 3),
        shrinkflation_rate=0,
        promo_rate=0,
        fake_sale_rate=0,
        macro_shift_rate=1,
        macro_series=(0.04,) * 8,
        repricing_noise=0,
    )
    dataset = generate(config)
    rows = defaultdict(list)
    for event in dataset.events:
        rows[event["external_sku"]].append(event)
    for profile in dataset.profiles:
        macro_label = next(label for label in dataset.truth if label.sku == profile.sku)
        start = (macro_label.date - config.start_date).days
        for day, event in enumerate(rows[profile.sku]):
            holiday_factor = (
                1 - config.holiday_discount * profile.holiday_sensitivity if day == 1 else 1
            )
            macro_factor = 1 + profile.macro_coefficient * 0.04 if day >= start else 1
            expected = round(profile.base_price * holiday_factor * macro_factor, 2)
            assert event["shelf_price"] == expected
        assert rows[profile.sku][1]["shelf_price"] < rows[profile.sku][0]["shelf_price"]


def test_zero_macro_series_has_no_fabricated_macro_truth() -> None:
    dataset = generate(
        SyntheticConfig(
            num_skus=5,
            days=8,
            macro_series=(0.0,) * 8,
            shrinkflation_rate=0,
            promo_rate=0,
            fake_sale_rate=0,
            macro_shift_rate=1,
        )
    )
    assert not dataset.truth


def test_macro_label_waits_for_first_visible_pressure() -> None:
    dataset = generate(
        SyntheticConfig(
            seed=42,
            num_skus=10,
            days=10,
            macro_series=(0.0,) * 9 + (0.04,),
            shrinkflation_rate=0,
            promo_rate=0,
            fake_sale_rate=0,
            macro_shift_rate=1,
            repricing_noise=0,
            holiday_discount=0,
        )
    )
    assert len(dataset.truth) == 10
    assert all(label.kind == "macro_shift" for label in dataset.truth)
    assert all(label.date == date(2026, 1, 10) for label in dataset.truth)


def test_seeded_noise_changes_prices_without_changing_package_sizes() -> None:
    dataset = generate(
        SyntheticConfig(
            seed=42,
            num_skus=5,
            days=20,
            shrinkflation_rate=0,
            promo_rate=0,
            fake_sale_rate=0,
            macro_shift_rate=0,
            holiday_discount=0,
            repricing_noise=0.02,
        )
    )
    sku_events = [event for event in dataset.events if event["external_sku"] == "syn-000001"]
    assert len({event["shelf_price"] for event in sku_events}) > 1
    assert {event["weight_raw"] for event in sku_events} == {"16 oz"}
    assert not dataset.truth


def test_single_day_and_zero_rates_do_not_invent_events() -> None:
    one_day = generate(SyntheticConfig(days=1, num_skus=5))
    assert len(one_day.events) == 5 and not one_day.truth
    zero = generate(
        SyntheticConfig(
            days=10,
            num_skus=5,
            shrinkflation_rate=0,
            promo_rate=0,
            fake_sale_rate=0,
            macro_shift_rate=0,
            repricing_noise=0,
            holiday_discount=0,
        )
    )
    assert not zero.truth
    assert (
        len(
            {event["shelf_price"] for event in zero.events if event["external_sku"] == "syn-000001"}
        )
        == 1
    )
    diagnostics = evaluate_baseline(zero.events, zero.truth)
    assert diagnostics.precision is None and diagnostics.recall is None


def test_writer_saves_truth_config_sources_and_synthetic_diagnostics(tmp_path: Path) -> None:
    dataset = generate(SyntheticConfig(num_skus=10, days=12))
    assert write_dataset(dataset, tmp_path) == {
        "skus": 10,
        "events": 120,
        "truth": len(dataset.truth),
    }
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["config"] == dataset.config.model_dump(mode="json")
    assert manifest["is_synthetic"] is True
    assert manifest["region"] == "synthetic"
    assert manifest["diagnostics"] == json.loads(
        canonical_json(asdict(evaluate_baseline(dataset.events, dataset.truth)))
    )
    events = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert events == dataset.events
    sources = [
        json.loads(line) for line in (tmp_path / "source_payloads.jsonl").read_text().splitlines()
    ]
    for source, event in zip(sources, events, strict=True):
        assert source["is_synthetic"] is True
        assert source["payload"] == {
            key: value for key, value in event.items() if key != "source_sha256"
        }
        assert (
            hashlib.sha256(canonical_json(source["payload"]).encode()).hexdigest()
            == event["source_sha256"]
        )
    truth = [
        json.loads(line) for line in (tmp_path / "ground_truth.jsonl").read_text().splitlines()
    ]
    assert truth == [label.to_record() for label in dataset.truth]


def test_diagnostics_reject_unlabeled_real_events_before_writing(tmp_path: Path) -> None:
    dataset = generate(SyntheticConfig(num_skus=1, days=3))
    dataset.events[0]["is_synthetic"] = False
    output = tmp_path / "must-not-exist"
    with pytest.raises(ValueError, match="synthetic"):
        write_dataset(dataset, output)
    assert not output.exists()
