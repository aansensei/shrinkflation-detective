"""Shortfall projections use observation dates and retain quantity and vintage blockers."""

from datetime import date

from services.ml.readiness_blockers import series_shortfall, summarize


def row(basis="kg", longest=5, latest=2, last="2026-12-15"):
    return {"basis": basis, "longest_streak": longest, "latest_streak": latest,
            "last_date": last}


def test_shortfall_uses_latest_not_best_run_and_restarts_stale_runs():
    result = series_shortfall(row(), date(2026, 12, 15))
    assert result["missing_best_45"] == 40
    assert result["additional_daily_observations_45"] == 43
    assert result["conditional_projection_45"] == "2027-01-27"
    stale = series_shortfall(row(last="2026-12-13"), date(2026, 12, 15))
    assert stale["additional_daily_observations_45"] == 45
    assert stale["conditional_projection_45"] == "2027-01-29"


def test_package_quantity_has_no_projected_normalized_completion_date():
    result = summarize([row(), row("package", longest=130)], date(2026, 12, 15))
    assert result["quantity_evidence_missing"] == 1
    assert result["gates"]["45"]["series_short"] == 1
    assert result["gates"]["130"]["missing_days_total"] == 125
    assert result["series_shortfalls"][1]["conditional_projection_45"] is None
    assert "do not" in result["projection_assumption"]
    assert summarize([], date(2026, 12, 15))["gates"]["45"]["maximum_missing_days"] == 0


def test_existing_complete_run_needs_no_extra_daily_observations():
    result = series_shortfall(row(longest=130, last="2026-12-01"), date(2026, 12, 15))
    for target in (45, 130):
        assert result[f"missing_best_{target}"] == 0
        assert result[f"additional_daily_observations_{target}"] == 0
        assert result[f"conditional_projection_{target}"] is None


def test_cli_writes_per_series_output_and_keeps_state_untouched(tmp_path, monkeypatch):
    import json
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from services.ml import readiness_blockers

    state = tmp_path / "state.sqlite3"
    state.write_bytes(b"fixture state")

    def assess(path, *, as_of, series_output_path):
        assert path == state
        series_output_path.write_text(
            "basis,longest_streak,latest_streak,last_date\nkg,2,2,2026-12-15\n",
            encoding="utf-8")
        return SimpleNamespace(as_of=datetime(2026, 12, 15, tzinfo=UTC),
                               state_sha256="a" * 64, decision="NO GO",
                               reasons=("historical_revision_availability_unverified",),
                               collection=None)

    monkeypatch.setattr(readiness_blockers, "assess_readiness", assess)
    output = tmp_path / "report"
    assert readiness_blockers.main([
        "--state", str(state), "--output-dir", str(output),
        "--as-of", "2026-12-15T00:00:00+00:00",
    ]) == 0
    result = json.loads((output / "blockers.json").read_text())
    assert result["series"] == 1
    assert result["series_shortfalls"][0]["missing_best_45"] == 43
    assert result["decision"] == "NO GO"
    assert state.read_bytes() == b"fixture state"


def test_cli_rejects_output_directory_containing_state(tmp_path):
    import pytest

    from services.ml.readiness_blockers import main

    state = tmp_path / "state.sqlite3"
    state.write_bytes(b"preserve fixture")
    with pytest.raises(SystemExit):
        main(["--state", str(state), "--output-dir", str(tmp_path)])
    assert state.read_bytes() == b"preserve fixture"
