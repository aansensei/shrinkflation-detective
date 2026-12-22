"""The one page case study quotes the committed artifacts."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "apps/web/public/data"


def test_one_page_figures_match_the_artifacts():
    page = (ROOT / "docs/CASE_STUDY_ONE_PAGE.md").read_text("utf-8")
    study = json.loads((DATA / "package-size-study.json").read_text("utf-8"))
    precision = json.loads((DATA / "package-size-precision-combined.json").read_text("utf-8"))
    head, source = study["headline"], study["provenance"]
    second = precision["waves"]["second"]
    expected = [
        f"{source['us_rows']:,}",
        f"{source['unique_barcodes']:,}",
        f"{head['total_reductions']} and {head['total_enlargements']}",
        f"{head['overall_reduction_share_pct']:.2f}% (95% interval "
        f"{head['overall_ci_low']:.2f} to {head['overall_ci_high']:.2f})",
        f"{precision['sample_size']} of {precision['population_size']} events",
        f"{second['records_opened']} of {second['sample_size']} events",
        f"{precision['waves']['first']['unsure']} of {precision['waves']['first']['sample_size']}",
        f"{second['unsure']} of {second['sample_size']} in the second",
    ]
    for scenario in precision["scenarios"].values():
        expected.append(
            f"{scenario['precision_pct']:.2f}% (95% interval "
            f"{scenario['ci_low']:.2f} to {scenario['ci_high']:.2f})"
        )
    assert [text for text in expected if text not in page] == []
