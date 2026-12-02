"""Point-in-time leakage tests (including Hypothesis property test) for macro_bridge."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from services.ml.macro_bridge import FixtureMacro, MacroObservation

try:
    from hypothesis import given
    from hypothesis import strategies as st

    HAS_HYPOTHESIS = True
except ImportError:
    HAS_HYPOTHESIS = False


def test_revision_vintage_respects_forecast_cutoff() -> None:
    """July 2026 CPI was revised on 2026-09-15; earlier cutoffs must see the first print."""
    macro = FixtureMacro()

    before_revision = datetime(2026, 9, 1, 0, 0, tzinfo=UTC)
    rows_before = macro.get_asof("CPIAUCSL", before_revision)
    july_before = [r for r in rows_before if r.observation_date == date(2026, 7, 1)]
    assert len(july_before) == 1
    assert july_before[0].value == 315.1
    assert all(r.available_at <= before_revision for r in rows_before)

    after_revision = datetime(2026, 9, 20, 0, 0, tzinfo=UTC)
    rows_after = macro.get_asof("CPIAUCSL", after_revision)
    july_after = [r for r in rows_after if r.observation_date == date(2026, 7, 1)]
    assert len(july_after) == 1
    assert july_after[0].value == 315.4
    assert all(r.available_at <= after_revision for r in rows_after)


def test_naive_forecast_time_is_rejected() -> None:
    macro = FixtureMacro()
    try:
        macro.get_asof("CPIAUCSL", datetime(2026, 10, 1, 12, 0))
    except ValueError:
        return
    raise AssertionError("Expected ValueError for timezone-naive forecast_time")


def _check_no_future_leakage(
    vintages: list[tuple[int, int, float]],
    cutoff_days: int,
) -> None:
    anchor = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)
    observations = [
        MacroObservation(
            series_id="PPIACO",
            observation_date=date(2025, 1, 1) + timedelta(days=obs_offset),
            available_at=anchor + timedelta(days=avail_offset),
            value=val,
        )
        for obs_offset, avail_offset, val in vintages
    ]
    forecast_time = anchor + timedelta(days=cutoff_days)
    macro = FixtureMacro(observations=observations)
    returned = macro.get_asof("PPIACO", forecast_time)

    # Core invariant: no returned macro observation may be published after forecast_time.
    for row in returned:
        assert row.available_at <= forecast_time

    # Every returned observation_date appears at most once (latest known vintage only).
    obs_dates = [r.observation_date for r in returned]
    assert len(obs_dates) == len(set(obs_dates))


if HAS_HYPOTHESIS:

    @given(
        vintages=st.lists(
            st.tuples(
                st.integers(min_value=0, max_value=365),
                st.integers(min_value=0, max_value=400),
                st.floats(min_value=50.0, max_value=500.0, allow_nan=False, allow_infinity=False),
            ),
            min_size=1,
            max_size=30,
        ),
        cutoff_days=st.integers(min_value=0, max_value=420),
    )
    def test_hypothesis_no_future_macro_leakage(
        vintages: list[tuple[int, int, float]],
        cutoff_days: int,
    ) -> None:
        _check_no_future_leakage(vintages, cutoff_days)

else:

    def test_deterministic_no_future_macro_leakage_fallback() -> None:
        sample_vintages = [(0, 15, 280.1), (0, 45, 281.4), (30, 50, 285.0), (60, 100, 290.2)]
        for cutoff in (0, 14, 15, 44, 45, 50, 99, 100, 120):
            _check_no_future_leakage(sample_vintages, cutoff)
