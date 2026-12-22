"""Load measurement arithmetic and event contract, without any live service."""

from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from types import ModuleType, SimpleNamespace

import pytest

from services.streaming import load_measurement
from services.streaming.events import prepare_event
from services.streaming.load_measurement import (
    PRODUCTS,
    OffsetSampler,
    build_event,
    event_latencies,
    main,
    measure_load,
    peak_backlog,
    render_markdown,
    send_step,
    summarize_step,
)

BASE = datetime(2026, 1, 1, tzinfo=UTC)
SENT = [(10, 0.0), (11, 1.0), (12, 2.0), (13, 3.0)]
PREFIX = "validation-1-"
DATABASE_URL = "postgresql://fictional-host/fictional-database"
SPARK_STATE = {"OOMKilled": False, "ExitCode": 0, "Running": True}


class FakeStack:
    """One topic partition, the Spark checkpoint and the PostgreSQL count behind one counter.

    The partition already holds events, as it does after the correctness stage.
    """

    def __init__(self, first_offset=11, commits=True):
        self.first = self.end = self.committed = first_offset
        self.commits = commits
        self.flushed = False
        self.values = []

    def send(self, topic, value, partition):
        offset, self.end = self.end, self.end + 1
        self.values.append((topic, partition, value))

        def get(timeout):
            assert self.flushed, "receipts are read only after the flush"
            return SimpleNamespace(offset=offset)

        return SimpleNamespace(get=get)

    def flush(self):
        self.flushed = True

    def close(self):
        pass

    def checkpoint(self):
        if self.commits:
            self.committed = self.end
        return json.dumps({PREFIX + "groceries": {"0": self.committed}})

    def execute(self, query):
        return SimpleNamespace(fetchone=lambda: (self.committed - self.first,))


def install(monkeypatch, stack, isolated="true", prefix=PREFIX):
    """Point measure_load at the fake stack and return the log of driver and Docker use."""
    used = []

    @contextmanager
    def connect(url, autocommit):
        used.append("postgres")
        yield stack

    def producer(bootstrap_servers):
        used.append("kafka")
        return stack

    def compose(*args):
        used.append("docker")
        return stack.checkpoint()

    def spark_state():
        used.append("docker")
        return SPARK_STATE

    class Resources:
        def __init__(self):
            self.thread = SimpleNamespace(ident=None, start=self.start)

        def start(self):
            used.append("docker")
            self.thread.ident = 1

        def finish(self):
            return {"samples": 0}

    psycopg, kafka = ModuleType("psycopg"), ModuleType("kafka")
    psycopg.connect, kafka.KafkaProducer = connect, producer
    monkeypatch.setitem(sys.modules, "psycopg", psycopg)
    monkeypatch.setitem(sys.modules, "kafka", kafka)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", "fictional-host:9092")
    monkeypatch.setenv("KAFKA_TOPIC_PREFIX", prefix)
    if isolated is None:
        monkeypatch.delenv("STREAM_VALIDATION_ISOLATED", raising=False)
    else:
        monkeypatch.setenv("STREAM_VALIDATION_ISOLATED", isolated)
    monkeypatch.setattr(load_measurement, "_compose", compose)
    monkeypatch.setattr(load_measurement, "spark_process_state", spark_state)
    monkeypatch.setattr(load_measurement, "ResourceSampler", Resources)
    monkeypatch.setattr(load_measurement, "RATES", (20, 40))
    monkeypatch.setattr(load_measurement, "STEP_SECONDS", 1)
    monkeypatch.setattr(load_measurement, "SAMPLE_SECONDS", 0.01)
    # The waits become a spin that ends at the next checkpoint sample.
    monkeypatch.setattr(load_measurement.time, "sleep", lambda seconds: None)
    return used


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


def test_send_step_keeps_the_schedule_and_returns_one_pair_per_event_in_order(monkeypatch):
    clock = SimpleNamespace(now=100.0)

    def sleep(seconds):
        clock.now += seconds

    monkeypatch.setattr(
        load_measurement, "time", SimpleNamespace(monotonic=lambda: clock.now, sleep=sleep)
    )
    stack = FakeStack(first_offset=11)
    events = [build_event(i, BASE) for i in range(5)]
    sent = send_step(stack, "topic", events, rate=10)
    assert [offset for offset, _ in sent] == [11, 12, 13, 14, 15]
    assert [at for _, at in sent] == pytest.approx([100.0, 100.1, 100.2, 100.3, 100.4])
    assert stack.values == [("topic", 0, json.dumps(event).encode()) for event in events]


@pytest.mark.parametrize(
    ("isolated", "prefix"),
    [(None, PREFIX), ("false", PREFIX), ("true", "retail-"), ("true", "")],
    ids=["isolation unset", "isolation false", "production prefix", "empty prefix"],
)
def test_measure_load_refuses_a_stack_that_is_not_isolated(monkeypatch, tmp_path, isolated, prefix):
    stack = FakeStack()
    used = install(monkeypatch, stack, isolated=isolated, prefix=prefix)
    report = measure_load()
    assert report["completed"] is False and report["error_type"] == "RuntimeError"
    assert report["steps"] == [] and "resources" not in report
    assert used == [] and stack.values == []
    assert DATABASE_URL not in json.dumps(report)
    assert main(["--output-dir", str(tmp_path)]) == 1
    assert json.loads((tmp_path / "load.json").read_text("utf-8")) == report
    assert "Completed all rate steps: False" in (tmp_path / "load.md").read_text("utf-8")


def test_measure_load_keeps_only_the_class_of_a_driver_error(monkeypatch):
    install(monkeypatch, FakeStack())

    def connect(url, autocommit):
        raise OSError(f"connection to {url} failed")

    monkeypatch.setattr(sys.modules["psycopg"], "connect", connect)
    report = measure_load()
    assert report["completed"] is False and report["error_type"] == "OSError"
    assert report["spark_process"] == SPARK_STATE and report["resources"] == {"samples": 0}
    assert DATABASE_URL not in json.dumps(report)


def test_measure_load_stops_at_a_step_that_does_not_drain(monkeypatch):
    stack = FakeStack(commits=False)
    install(monkeypatch, stack)
    monkeypatch.setattr(load_measurement, "DRAIN_TIMEOUT_SECONDS", 0.05)
    report = measure_load()
    assert report["completed"] is False and report["error_type"] == "AssertionError"
    (step,) = report["steps"]
    assert step["events_sent"] == 20 and step["events_committed"] == 0
    assert not step["drained"] and step["latency_seconds"] is None
    assert step["observations_added"] == 0 and len(stack.values) == 20


def test_a_finished_step_is_on_disk_before_the_next_one_starts(monkeypatch, tmp_path):
    stack = FakeStack()
    install(monkeypatch, stack)
    seen = []
    send = stack.send

    def spy(topic, value, partition):
        path = tmp_path / "load.json"
        seen.append(len(json.loads(path.read_text("utf-8"))["steps"]) if path.exists() else 0)
        return send(topic, value, partition)

    monkeypatch.setattr(stack, "send", spy)
    measure_load(tmp_path)
    assert seen == [0] * 20 + [1] * 40


def test_measure_load_completes_each_step_on_a_partition_that_already_holds_events(monkeypatch):
    stack = FakeStack(first_offset=11)
    install(monkeypatch, stack)
    report = measure_load()
    assert report["completed"] is True and "error_type" not in report
    assert [step["events_sent"] for step in report["steps"]] == [20, 40]
    assert [step["events_committed"] for step in report["steps"]] == [20, 40]
    assert [step["observations_added"] for step in report["steps"]] == [20, 40]
    assert [step["observations_stored_before"] for step in report["steps"]] == [0, 20]
    assert all(step["drained"] and step["peak_backlog_events"] <= step["events_sent"]
               for step in report["steps"])
    assert stack.end == 11 + 60
