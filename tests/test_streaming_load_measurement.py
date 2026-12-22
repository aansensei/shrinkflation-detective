"""Load measurement arithmetic and event contract, without any live service."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from services.streaming.events import prepare_event
from services.streaming.load_measurement import (
    PRODUCTS,
    OffsetSampler,
    build_event,
    event_latencies,
    peak_backlog,
    render_markdown,
    summarize_step,
)

BASE = datetime(2026, 1, 1, tzinfo=UTC)
SENT = [(10, 0.0), (11, 1.0), (12, 2.0), (13, 3.0)]


def test_generated_events_pass_the_strict_contract_and_include_a_shrink():
    events = [build_event(i, BASE) for i in (0, 1, PRODUCTS * 19)]
    for event in events:
        prepared, reason = prepare_event(json.dumps(event), allow_synthetic=True)
        assert reason is None and prepared is not None
    assert [e["weight_raw"] for e in events] == ["500 g", "500 g", "450 g"]
    assert events[0]["external_sku"] == events[2]["external_sku"]
    assert events[0]["observed_at"] < events[1]["observed_at"] < events[2]["observed_at"]


def test_latency_uses_the_first_sample_covering_each_offset():
    commits = [(10, 0.5), (12, 4.0), (14, 6.0)]
    assert event_latencies(SENT, commits) == [4.0, 3.0, 4.0, 3.0]
    assert event_latencies(SENT, commits[:2]) == [4.0, 3.0]
    assert peak_backlog(SENT, commits) == 2


def test_step_summary_reports_throughput_only_when_drained():
    done = summarize_step(1, SENT, [(10, 0.5), (14, 8.0)])
    assert done["drained"] and done["committed_events_per_second"] == 0.5
    assert done["drain_seconds_after_last_send"] == 5.0
    assert done["median_sample_interval_seconds"] == 7.5
    stalled = summarize_step(1, SENT, [(10, 0.5), (12, 4.0)])
    assert not stalled["drained"] and stalled["events_committed"] == 2
    assert "committed_events_per_second" not in stalled
    text = render_markdown({"completed": False, "steps": [done, stalled]})
    assert "| 1 | 4 | 2 | n/a |" in text and "not a capacity" in text


def test_offset_sampler_reads_the_requested_partition():
    sampler = OffsetSampler("topic", read=lambda: '{"topic": {"0": 7}, "other": {"0": 99}}')
    assert sampler.committed == 0
    sampler.sample()
    assert sampler.committed == 7
