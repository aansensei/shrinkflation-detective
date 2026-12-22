"""Measure the isolated streaming stack at stated event rates, using fictional events.

Latency runs from a send to the first observation of the Spark checkpoint offset that covers
it, so it includes the trigger wait and is rounded up by the measured sample interval. These are
measurements of one disposable runner, not a capacity or service level claim.
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

from services.streaming.live_validation import (
    CHECKPOINT_READER,
    ResourceSampler,
    _compose,
    latency_percentiles,
    spark_process_state,
)

RATES = (5, 20, 50, 100)
STEP_SECONDS = 60
PRODUCTS = 200
DRAIN_TIMEOUT_SECONDS = 300
SAMPLE_SECONDS = 0.5


def build_event(index: int, base_time: datetime) -> dict[str, Any]:
    """One valid fictional observation; every product shrinks once per 20 of its events."""
    product = index % PRODUCTS
    weight = 450 if (index // PRODUCTS) % 20 == 19 else 500
    return {
        "retailer": "synthetic",
        "region": "synthetic",
        "is_synthetic": True,
        "external_sku": f"load-{product:04d}",
        "name": f"Fictional load item {product:04d}",
        "brand": "Fictional",
        "category": "groceries",
        "shelf_price": 2.0 + (index // PRODUCTS) % 3 * 0.1,
        "weight_raw": f"{weight} g",
        "observed_at": (base_time + timedelta(milliseconds=index)).isoformat(),
        "source_sha256": f"{index:064x}",
    }


def event_latencies(
    sent: list[tuple[int, float]], commits: list[tuple[int, float]]
) -> list[float]:
    """Seconds from each send to the first sample whose committed offset covers it.

    sent holds (offset, time) and commits holds (next offset to read, time), both ascending.
    Events that no sample covers are left out.
    """
    latencies, position = [], 0
    for offset, sent_at in sent:
        while position < len(commits) and commits[position][0] <= offset:
            position += 1
        if position == len(commits):
            break
        latencies.append(commits[position][1] - sent_at)
    return latencies


def peak_backlog(sent: list[tuple[int, float]], commits: list[tuple[int, float]]) -> int:
    """Largest number of events sent but not yet committed at any sample time."""
    peak, produced = 0, 0
    for committed, at in commits:
        while produced < len(sent) and sent[produced][1] <= at:
            produced += 1
        done = committed - sent[0][0]
        peak = max(peak, produced - max(0, min(done, len(sent))))
    return peak


def median_interval(commits: list[tuple[int, float]]) -> float | None:
    gaps = [b[1] - a[1] for a, b in zip(commits, commits[1:], strict=False)]
    return round(median(gaps), 3) if gaps else None


def summarize_step(
    rate: int, sent: list[tuple[int, float]], commits: list[tuple[int, float]]
) -> dict[str, Any]:
    """Aggregate one rate step. A step is drained only when every event is covered."""
    latencies = event_latencies(sent, commits)
    drained = len(latencies) == len(sent)
    result: dict[str, Any] = {
        "target_events_per_second": rate,
        "events_sent": len(sent),
        "events_committed": len(latencies),
        "drained": drained,
        "send_seconds": round(sent[-1][1] - sent[0][1], 1),
        "peak_backlog_events": peak_backlog(sent, commits),
        # Each checkpoint read runs inside the Spark container, so reads are slower than
        # the requested pause. This is the resolution of the latency figures.
        "median_sample_interval_seconds": median_interval(commits),
        "latency_seconds": latency_percentiles(latencies) if latencies else None,
    }
    if drained:
        end = next(at for committed, at in commits if committed > sent[-1][0])
        result["committed_events_per_second"] = round(len(sent) / (end - sent[0][1]), 1)
        result["drain_seconds_after_last_send"] = round(end - sent[-1][1], 1)
    return result


class OffsetSampler:
    """Poll the committed offset of one topic partition until stopped."""

    def __init__(self, topic: str, read: Callable[[], str] | None = None) -> None:
        self.topic = topic
        self.read = read or (
            lambda: _compose("exec", "-T", "spark", "python", "-c", CHECKPOINT_READER)
        )
        self.commits: list[tuple[int, float]] = []
        self.failures = 0
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def sample(self) -> None:
        offsets = json.loads(self.read())
        committed = int(offsets.get(self.topic, {}).get("0", 0))
        self.commits.append((committed, time.monotonic()))

    def _run(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.sample()
            except Exception:
                self.failures += 1
            self.stop_event.wait(SAMPLE_SECONDS)

    @property
    def committed(self) -> int:
        return self.commits[-1][0] if self.commits else 0


def send_step(
    producer: Any, topic: str, events: list[dict[str, Any]], rate: int
) -> list[tuple[int, float]]:
    """Send on a fixed schedule without waiting for receipts, then collect the offsets."""
    start = time.monotonic()
    pending = []
    for i, event in enumerate(events):
        delay = start + i / rate - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        sent_at = time.monotonic()
        pending.append(
            (producer.send(topic, value=json.dumps(event).encode(), partition=0), sent_at)
        )
    producer.flush()
    return [(future.get(timeout=30).offset, sent_at) for future, sent_at in pending]


def measure_load(output_dir: Path | None = None) -> dict[str, Any]:
    """Run each rate step in turn on the live stack; stop at the first step that fails."""
    report: dict[str, Any] = {
        "schema_version": 1,
        "fixture_kind": "fictional events, not public price evidence",
        "products": PRODUCTS,
        "step_seconds": STEP_SECONDS,
        "sample_pause_seconds": SAMPLE_SECONDS,
        "max_offsets_per_trigger": 500,
        "trigger_seconds": 5,
        "steps": [],
        "completed": False,
    }
    resources = ResourceSampler()
    try:
        from contextlib import ExitStack

        import psycopg
        from kafka import KafkaProducer

        if os.getenv("STREAM_VALIDATION_ISOLATED") != "true":
            raise RuntimeError("Requires an explicitly isolated disposable stack")
        prefix = os.environ["KAFKA_TOPIC_PREFIX"]
        if not prefix.startswith("validation-"):
            raise RuntimeError("Requires isolated validation topics")
        topic = prefix + "groceries"
        resources.thread.start()
        with ExitStack() as stack:
            pg = stack.enter_context(psycopg.connect(os.environ["DATABASE_URL"], autocommit=True))
            producer = KafkaProducer(bootstrap_servers=os.environ["KAFKA_BOOTSTRAP_SERVERS"])
            stack.callback(producer.close)

            def stored() -> int:
                row = pg.execute(
                    "SELECT COUNT(*) FROM stream_price_observations o JOIN products p "
                    "USING (product_id) WHERE p.external_sku LIKE 'load-%'"
                ).fetchone()
                assert row is not None
                return int(row[0])

            base_time = datetime.now(UTC).replace(microsecond=0) - timedelta(days=1)
            index = 0
            for rate in RATES:
                events = [build_event(index + i, base_time) for i in range(rate * STEP_SECONDS)]
                index += len(events)
                before = stored()
                sampler = OffsetSampler(topic)
                sampler.sample()
                sampler.thread.start()
                try:
                    sent = send_step(producer, topic, events, rate)
                    deadline = time.monotonic() + DRAIN_TIMEOUT_SECONDS
                    while sampler.committed <= sent[-1][0] and time.monotonic() < deadline:
                        time.sleep(1)
                finally:
                    sampler.stop_event.set()
                    sampler.thread.join(timeout=40)
                step = summarize_step(rate, sent, sampler.commits)
                step["observations_stored_before"] = before
                step["observations_added"] = stored() - before
                step["sampling_failures"] = sampler.failures
                report["steps"].append(step)
                # A cancelled job still uploads the steps that finished.
                if output_dir is not None:
                    write_report(report, output_dir)
                if not step["drained"] or step["observations_added"] != len(events):
                    raise AssertionError("A rate step did not persist every event")
            report["completed"] = True
    except Exception as exc:
        # Driver messages can contain connection strings, so only the class is kept.
        report["error_type"] = type(exc).__name__
        # A refused run has started nothing, so it does not query Docker.
        if resources.thread.ident is not None:
            try:
                report["spark_process"] = spark_process_state()
            except Exception:
                report["spark_process"] = None
    finally:
        if resources.thread.ident is not None:
            report["resources"] = resources.finish()
    return report


def render_markdown(report: dict[str, Any]) -> str:
    """Summarize the steps with the limits needed to read them."""
    lines = [
        "# Streaming load measurement", "",
        f"Completed all rate steps: {report['completed']}", "",
        "| Target events/s | Sent | Committed | Committed/s | p50 s | p95 s | Peak backlog |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for step in report["steps"]:
        latency = step["latency_seconds"] or {}
        lines.append(
            f"| {step['target_events_per_second']} | {step['events_sent']} | "
            f"{step['events_committed']} | {step.get('committed_events_per_second', 'n/a')} | "
            f"{latency.get('p50', 'n/a')} | {latency.get('p95', 'n/a')} | "
            f"{step['peak_backlog_events']} |"
        )
    lines.extend([
        "",
        "Fictional events on one disposable GitHub runner, one Kafka partition, Spark local[2].",
        "Intake is capped at 500 events per 5 second trigger. Latency includes the trigger wait.",
        "The cap equals 100 events per second, so that step cannot show spare capacity.",
        "Committed/s cannot exceed the send rate and includes the wait for the last commit.",
        "Stored observations grow from step to step and each batch reads them again.",
        "Resource peaks in load.json cover all steps together.",
        "These figures are not a capacity, cost or service level claim.",
    ])
    return "\n".join(lines) + "\n"


def write_report(report: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "load.json").write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    (output_dir / "load.md").write_text(render_markdown(report), "utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    report = measure_load(args.output_dir)
    write_report(report, args.output_dir)
    return 0 if report["completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
