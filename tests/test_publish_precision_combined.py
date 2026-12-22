"""The combined release gate, exercised with fictional events and synthetic verdicts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from services.package_sizes import precision_wave2 as wave2
from services.package_sizes.precision import DEFAULT_MANIFEST, manifest_sha256
from services.package_sizes.publish_precision_combined import (
    PUBLIC_COMBINED,
    combined_sentence,
    public_combined,
    publish_combined,
)
from tests.test_package_size_precision_wave2 import fixture


def waves(tmp_path):
    events, first, _ = fixture(tmp_path)
    second = wave2.build_wave2(events, first, 12)
    a = [{**row, "owner_verdict": "real", "owner_notes": "private a"} for row in first["sample"]]
    b = [{**row, "owner_verdict": "unsure", "owner_notes": "private b"} for row in second["sample"]]
    return first, second, a, b


def test_combined_artifact_holds_aggregates_only(tmp_path):
    first, second, a, b = waves(tmp_path)
    score = wave2.score_combined(a, b, first, second)
    artifact = public_combined(score, a, b, first, second, records_opened=3)
    assert artifact["sample_size"] == 12
    assert artifact["waves"] == {
        "first": {"sample_size": 4, "unsure": 0},
        "second": {
            "sample_size": 8, "unsure": 8, "records_opened": 3,
            "regraded": 0, "regrade_changed": 0,
        },
    }
    assert artifact["wave1_manifest_sha256"] == manifest_sha256(first)
    assert artifact["wave2_manifest_sha256"] == manifest_sha256(second)
    text = json.dumps(artifact)
    assert "private" not in text and "strata" not in text
    assert all(row["event_id"] not in text for row in a + b)
    assert "Unsure verdicts were 0 of 4 in the first wave and 8 of 8" in combined_sentence(artifact)


@pytest.mark.parametrize("damage", ["score", "verdict", "opened"])
def test_combined_gate_rejects_inputs_that_do_not_replay(tmp_path, damage):
    first, second, a, b = waves(tmp_path)
    score = wave2.score_combined(a, b, first, second)
    opened = 3
    if damage == "score":
        score["scenarios"]["unsure_wrong"]["precision_pct"] += 1
    elif damage == "verdict":
        b[0]["owner_verdict"] = "false"
    else:
        opened = 9
    with pytest.raises(ValueError):
        public_combined(score, a, b, first, second, records_opened=opened)


def test_regrade_replaces_verdicts_and_is_disclosed(tmp_path):
    first, second, a, b = waves(tmp_path)
    later = [{**b[0], "owner_verdict": "real"}, dict(b[1])]
    merged = [later[0], *b[1:]]
    score = wave2.score_combined(a, merged, first, second)
    artifact = public_combined(
        score, a, b, first, second, records_opened=3, regrade_rows=later
    )
    assert artifact["waves"]["second"]["unsure"] == 7
    assert artifact["waves"]["second"]["regraded"] == 2
    assert artifact["waves"]["second"]["regrade_changed"] == 1
    assert "2 second wave events were graded again after the results were seen, changing 1." in (
        combined_sentence(artifact)
    )
    for bad in ([later[0], later[0]], [a[0]], [{**b[0], "description_before": "Edited"}]):
        with pytest.raises(ValueError):
            public_combined(score, a, b, first, second, records_opened=3, regrade_rows=bad)


def test_failed_gate_writes_nothing(tmp_path):
    first, second, a, b = waves(tmp_path)
    paths = {name: tmp_path / name for name in ("score", "w1", "w2", "m1", "m2")}
    paths["score"].write_text("{}", encoding="utf-8")
    paths["m1"].write_text(json.dumps(first), encoding="utf-8")
    paths["m2"].write_text(json.dumps(second), encoding="utf-8")
    for name, rows in (("w1", a), ("w2", b)):
        lines = [",".join(rows[0])] + [
            ",".join(f'"{value}"' for value in row.values()) for row in rows
        ]
        paths[name].write_text("\n".join(lines) + "\n", encoding="utf-8")
    readme = tmp_path / "README.md"
    readme.write_text("unchanged", encoding="utf-8")
    output = tmp_path / "public.json"
    with pytest.raises(ValueError):
        publish_combined(
            paths["score"], paths["w1"], paths["w2"], records_opened=1,
            wave1_manifest=paths["m1"], wave2_manifest=paths["m2"],
            output=output, readme=readme,
        )
    assert not output.exists() and readme.read_text("utf-8") == "unchanged"


def test_published_combined_artifact_matches_frozen_manifests_and_web_validator():
    artifact = json.loads(PUBLIC_COMBINED.read_text("utf-8"))
    first = json.loads(DEFAULT_MANIFEST.read_text("utf-8"))
    second = json.loads(wave2.WAVE2_MANIFEST.read_text("utf-8"))
    combined = wave2.combine_manifests(first, second)
    assert artifact["wave1_manifest_sha256"] == manifest_sha256(first)
    assert artifact["wave2_manifest_sha256"] == manifest_sha256(second)
    assert artifact["manifest_sha256"] == manifest_sha256(combined)
    assert artifact["sample_size"] == combined["sample_size"]
    validator = Path("apps/web/src/lib/packageSizePrecision.ts").read_text("utf-8")
    for key in ("wave1_manifest_sha256", "wave2_manifest_sha256", "manifest_sha256"):
        assert artifact[key] in validator
