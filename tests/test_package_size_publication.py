"""Guard the committed study and its published numerical claims without the USDA zip."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from services.package_sizes.rates import DEFAULT_BOOTSTRAP_REPLICATES
from services.package_sizes.robustness import is_borderline

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "apps/web/public/data/package-size-study.json"


def validate_publication(payload: dict, readme: str, findings: str) -> None:
    headline, provenance = payload["headline"], payload["provenance"]
    red, enl = headline["total_reductions"], headline["total_enlargements"]
    share = headline["overall_reduction_share_pct"]
    assert red > 0 and enl > 0
    assert share == round(100 * red / (red + enl), 2)
    assert headline["overall_ci_low"] <= share <= headline["overall_ci_high"]
    for key, value in (("reductions", red), ("enlargements", enl)):
        assert sum(row[key] for row in payload["yearly"]) == value
        assert sum(row[key] for row in payload["by_source"]) == value
    assert (
        sum(row["updated_pairs"] for row in payload["yearly"])
        == (provenance["updated_pairs_total"])
    )
    for row in (
        payload["yearly"]
        + payload["by_source"]
        + payload["pooled_periods"]
        + payload["categories"]
        + payload["sensitivities"]
    ):
        r, e, estimate = row["reductions"], row["enlargements"], row["reduction_share_pct"]
        assert estimate == (round(100 * r / (r + e), 2) if r + e else None)
        if "total_events" in row:
            assert row["total_events"] == r + e
        if "reductions_per_1000" in row:
            assert row["reductions_per_1000"] == round(1000 * r / row["updated_pairs"], 2)
        if "reductions_per_1000_pairs" in row:
            assert row["reductions_per_1000_pairs"] == round(1000 * r / row["updated_pairs"], 2)
        if row["ci_low"] is not None:
            assert 0 <= row["ci_low"] <= estimate <= row["ci_high"] <= 100
    for period in payload["pooled_periods"]:
        years = [row for row in payload["yearly"] if row["year"] in period["years"]]
        providers = [row for row in payload["by_source"] if row["label"] == period["label"]]
        for key in ("reductions", "enlargements", "updated_pairs"):
            assert sum(row[key] for row in years) == period[key]
            assert sum(row[key] for row in providers) == period[key]
    pooled = next(row for row in payload["pooled_periods"] if row["label"] == "2022-2023")
    for key, field in (
        ("share_2022_2023_pct", "reduction_share_pct"),
        ("ci_2022_2023_low", "ci_low"),
        ("ci_2022_2023_high", "ci_high"),
    ):
        assert headline[key] == pooled[field]
    primary = next(row for row in payload["sensitivities"] if row["name"] == "2_to_25_pct")
    assert (
        primary["reductions"],
        primary["enlargements"],
        primary["ci_low"],
        primary["ci_high"],
        primary["median_reduction_pct"],
    ) == (
        red,
        enl,
        headline["overall_ci_low"],
        headline["overall_ci_high"],
        headline["median_reduction_pct"],
    )
    dedup = headline["brand_size_deduplicated"]
    dedup_row = next(
        row for row in payload["sensitivities"] if row["name"] == "brand_size_deduplicated"
    )
    for key in dedup:
        assert dedup[key] == dedup_row[key]
    li = {row["label"]: row for row in payload["by_source"] if row["source"] == "LI"}
    rise = payload["source_rise"]
    assert rise["points"] == round(
        li["2022-2023"]["reduction_share_pct"] - li["2021"]["reduction_share_pct"],
        2,
    )
    assert rise["ci_low"] <= rise["points"] <= rise["ci_high"]
    manifest = json.loads(
        (ROOT / "services/package_sizes/verification_manifest.json").read_text(
            encoding="utf-8",
        )
    )
    assert manifest["population_size"] == red + enl
    assert sum(manifest["stratum_populations"].values()) == red + enl
    assert manifest["zip_sha256"] == provenance["zip_sha256"]
    assert provenance["precision_status"] == "owner_graded_sample"
    assert provenance["verification_sample_size"] == manifest["sample_size"]

    assert f"{red:,} got smaller and {enl:,} got larger: {share:.2f} percent reductions" in readme
    assert (
        f"percent interval {headline['overall_ci_low']:.2f} to "
        f"{headline['overall_ci_high']:.2f}), with a median cut of "
        f"{headline['median_reduction_pct']:.2f} percent"
    ) in readme
    assert f"from {li['2021']['reduction_share_pct']:.2f}" in readme
    assert f"percent in 2021 to {li['2022-2023']['reduction_share_pct']:.2f} percent" in readme
    assert f"**{red:,} reductions** and **{enl:,} enlargements**" in findings
    assert f"**{share:.2f}%**" in findings
    assert (
        f"**`[{headline['overall_ci_low']:.2f}%, {headline['overall_ci_high']:.2f}%]`**" in findings
    )
    assert f"**{headline['median_reduction_pct']:.2f}%**" in findings
    assert f"**{headline['median_enlargement_pct']:.2f}%**" in findings
    assert f"`{provenance['updated_pairs_total']:,}` comparable updates" in findings
    assert f"`{provenance['barcodes_with_2plus_revisions']:,}` barcodes" in findings
    assert f"`{provenance['reversions_removed_primary']:,}` oscillating reversions" in findings
    assert f"`{provenance['us_rows']:,}` US rows" in findings
    assert f"`{provenance['unique_barcodes']:,}` normalized barcodes" in findings
    for label in ("2021", "2022-2023"):
        assert f"**{li[label]['reduction_share_pct']:.2f}%**" in findings
    assert f"`{rise['points']:.2f}` points" in findings
    assert f"`[{rise['ci_low']:.2f}, {rise['ci_high']:.2f}]`" in findings
    provider_names = {"LI": "Label Insight", "GDSN": "GDSN"}
    for row in payload["by_source"]:
        ci = (
            "suppressed"
            if row["is_suppressed"]
            else (f"{row['reduction_share_pct']:.2f}% ({row['ci_low']:.2f}, {row['ci_high']:.2f})")
        )
        assert (
            f"| {provider_names[row['source']]} | `{row['label']}` | "
            f"{row['updated_pairs']:,} | {row['reductions']} | {row['enlargements']} | "
            f"{row['reductions_per_1000_pairs']:.2f} | {ci} |"
        ) in findings

    for row in payload["yearly"]:
        if row["year"] < 2021:
            continue
        interval = (
            "suppressed"
            if row["is_suppressed"]
            else (f"{row['reduction_share_pct']:.2f}% ({row['ci_low']:.2f}, {row['ci_high']:.2f})")
        )
        assert (
            f"| `{row['year']}` | {row['updated_pairs']:,} | {row['reductions']} | "
            f"{row['enlargements']} | {row['reductions_per_1000']:.2f} | {interval} | "
            f"{row['median_reduction_pct']:.2f}% |"
        ) in findings
    sensitivity_labels = {
        "1_to_25_pct": "`1%` to `25%`",
        "2_to_25_pct": "`2%` to `25%` (primary)",
        "5_to_25_pct": "`5%` to `25%`",
        "2_pct_no_ceiling": "`>= 2%`, no ceiling",
        "brand_size_deduplicated": "Brand-size deduplicated",
    }
    for row in payload["sensitivities"]:
        assert (
            f"| {sensitivity_labels[row['name']]} | {row['reductions']:,} | "
            f"{row['enlargements']:,} | {row['reduction_share_pct']:.2f}% "
            f"({row['ci_low']:.2f}, {row['ci_high']:.2f}) | "
            f"{row['median_reduction_pct']:.2f}% |"
        ) in findings
    for row in payload["categories"]:
        assert (
            f"| {row['category']} | {row['updated_pairs']:,} | {row['reductions']} | "
            f"{row['enlargements']} | {row['reductions_per_1000']:.2f} | "
            f"{row['reduction_share_pct']:.2f}% ({row['ci_low']:.2f}, "
            f"{row['ci_high']:.2f}) | {row['median_reduction_pct']:.2f}% |"
        ) in findings
    assert f"`{provenance['cross_source_events']}` counted changes cross" in findings
    robustness = payload["robustness"]
    assert robustness["status"] == "post_hoc"
    assert robustness["bootstrap_replicates"] == DEFAULT_BOOTSTRAP_REPLICATES == 10000
    labels = {
        "without_largest_1": "Without largest owner",
        "without_largest_5": "Without largest 5 owners",
        "without_largest_10": "Without largest 10 owners",
        "equal_brand_owner": "Equal owner weight",
        "without_unit_relabels": "Without single-form unit relabels within 3%",
        "without_cross_provider": "Without provider crossings",
    }
    for row in robustness["variants"] + robustness["leave_one_out"]:
        if row in robustness["variants"] or is_borderline(row):
            assert row["bootstrap_replicates"] == DEFAULT_BOOTSTRAP_REPLICATES
        if "second_seed" in row:
            second = row["second_seed"]
            assert second["bootstrap_replicates"] == DEFAULT_BOOTSTRAP_REPLICATES
            assert second["seed"] != row["seed"]
            if row["share_conclusion"] == "above":
                assert row["ci_low"] > 50 and second["ci_low"] > 50
            difference = row["label_insight"]
            if difference["conclusion"] == "above":
                assert difference["ci_low"] > 0 and second["label_insight_ci_low"] > 0
            elif difference["conclusion"] == "includes_threshold":
                assert difference["ci_low"] <= 0 <= difference["ci_high"]
                assert second["label_insight_ci_low"] <= 0 <= second["label_insight_ci_high"]
        assert row["events"] == row["reductions"] + row["enlargements"]
        assert row["ci_low"] <= row["reduction_share_pct"] <= row["ci_high"]
        if row["weighting"] == "event":
            assert row["reduction_share_pct"] == round(
                100 * row["reductions"] / row["events"],
                2,
            )
        difference = row["label_insight"]
        assert difference["ci_low"] <= difference["difference_points"] <= difference["ci_high"]
        if row.get("name") in labels:
            assert (
                f"| {labels[row['name']]} | {row['reduction_share_pct']:.2f}% "
                f"({row['ci_low']:.2f}, {row['ci_high']:.2f}) | "
                f"{difference['difference_points']:.2f} ({difference['ci_low']:.2f}, "
                f"{difference['ci_high']:.2f}) |"
            ) in findings
    for name, function in (("leave_one_out_min", min), ("leave_one_out_max", max)):
        assert robustness[name] == function(
            robustness["leave_one_out"],
            key=lambda row: row["reduction_share_pct"],
        )


def inputs():
    return (
        json.loads(STUDY.read_text(encoding="utf-8")),
        (ROOT / "README.md").read_text(encoding="utf-8"),
        (ROOT / "docs/PACKAGE_SIZE_FINDINGS.md").read_text(encoding="utf-8"),
    )


def test_published_study_and_narrative_claims_match():
    validate_publication(*inputs())


@pytest.mark.parametrize(
    "target", ["headline", "yearly", "provider", "share", "interval", "readme", "findings"]
)
def test_a_single_changed_published_number_is_detected(target):
    payload, readme, findings = inputs()
    payload = copy.deepcopy(payload)
    if target == "headline":
        payload["headline"]["total_reductions"] += 1
    elif target == "yearly":
        payload["yearly"][-1]["reductions"] += 1
    elif target == "provider":
        payload["by_source"][0]["enlargements"] += 1
    elif target == "share":
        payload["headline"]["overall_reduction_share_pct"] += 0.01
    elif target == "interval":
        payload["headline"]["overall_ci_low"] += 0.01
    elif target == "readme":
        readme = readme.replace(
            f"{payload['headline']['total_reductions']} got smaller", "0 got smaller", 1
        )
    else:
        findings = findings.replace(
            f"**{payload['headline']['total_reductions']} reductions**", "**0 reductions**", 1
        )
    with pytest.raises(AssertionError):
        validate_publication(payload, readme, findings)


def test_precision_publication_status_consistent_with_readme():
    from services.package_sizes.precision import DEFAULT_MANIFEST, manifest_sha256
    from services.package_sizes.publish_precision import (
        PUBLIC_PRECISION,
        render_readme,
        replace_claims,
    )
    from services.package_sizes.publish_precision_combined import (
        PUBLIC_COMBINED,
        combined_sentence,
    )

    readme = (ROOT / "README.md").read_text("utf-8")
    manifest = json.loads(DEFAULT_MANIFEST.read_text("utf-8"))
    validator = (ROOT / "apps/web/src/lib/packageSizePrecision.ts").read_text("utf-8")
    assert manifest_sha256(manifest) in validator
    artifact = json.loads(PUBLIC_PRECISION.read_text("utf-8")) if PUBLIC_PRECISION.exists() else {}
    if artifact.get("status") == "unmeasured" or not artifact:
        assert "event precision has not been measured yet" in readme
        assert "Event precision is not yet\nmeasured" in readme
        assert "scenarios" not in artifact
    else:
        assert artifact["manifest_sha256"] == manifest_sha256(manifest)
        assert artifact["sample_size"] == manifest["sample_size"]
        assert artifact["population_size"] == manifest["population_size"]
        assert artifact["zip_sha256"] == manifest["zip_sha256"]
        if PUBLIC_COMBINED.exists():
            combined = json.loads(PUBLIC_COMBINED.read_text("utf-8"))
            assert replace_claims(readme, combined_sentence(combined)) == readme
        else:
            assert render_readme(readme, artifact) == readme
