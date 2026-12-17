"""Check aggregation with fictional strata and private synthetic rows."""

import json
from pathlib import Path

import pytest

from services.package_sizes.precision import manifest_sha256
from services.package_sizes.sample_design import build_sample_design, export_sample_design


def test_sample_design_export_omits_individual_rows(tmp_path: Path) -> None:
    manifest = {
        "schema_version": 1,
        "stratum_populations": {"B": 7, "A": 11},
        "population_size": 18,
        "sample_size": 3,
        "sample": [
            {"stratum": "A", "event_id": "fictional-1"},
            {"stratum": "A", "event_id": "fictional-2"},
            {"stratum": "B", "event_id": "fictional-3"},
        ],
    }
    source = tmp_path / "synthetic-manifest.json"
    output = tmp_path / "aggregate.json"
    source.write_text(json.dumps(manifest), encoding="utf-8")
    export_sample_design(source, output)
    result = json.loads(output.read_text("utf-8"))
    assert result == {
        "schema_version": 1,
        "manifest_sha256": manifest_sha256(manifest),
        "population_size": 18,
        "sample_size": 3,
        "strata": [
            {"label": "A", "population": 11, "sample": 2},
            {"label": "B", "population": 7, "sample": 1},
        ],
    }
    assert "fictional" not in output.read_text("utf-8")
    manifest["population_size"] = 19
    with pytest.raises(ValueError, match="Invalid sample allocation"):
        build_sample_design(manifest)
