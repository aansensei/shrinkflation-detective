"""Offline tests for measured live-stack reporting and strict completion gates."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from services.streaming.live_validation import (
    STAGES,
    ResourceSampler,
    batch_reference,
    finish_report,
    latency_percentiles,
    live_fixture_batches,
    new_live_report,
    offsets_drained,
    parse_stats,
    postgres_snapshot,
    spark_process_state,
    validate_live_stack,
    write_live_report,
)
from services.streaming.validate_stack import DEFAULT_FIXTURES_DIR, DEFAULT_POSTGRES_DIR, main


@pytest.mark.parametrize("missing", STAGES)
def test_each_unmeasured_stage_blocks_complete_claim(missing: str) -> None:
    report = new_live_report()
    for name in STAGES:
        report["stages"][name] = {"status": "passed"}
    report["stages"][missing] = {"status": "not_run"}
    result = finish_report(report, 120)
    assert result["complete_live_services_verified"] is False
    assert result["services_not_tested"] == [missing]
    assert result[missing + "_verified"] is False
    assert result["runner_minutes"] == 2


def test_completion_requires_every_real_stage() -> None:
    report = new_live_report()
    for name in STAGES:
        report["stages"][name] = {"status": "passed"}
    assert finish_report(report, 1)["complete_live_services_verified"] is True


def test_percentiles_are_nearest_rank_and_reject_unmeasured_data() -> None:
    assert latency_percentiles(list(range(1, 101))) == {
        "samples": 100, "p50": 50, "p95": 95, "p99": 99,
    }
    for samples in ([], [float("nan")], [float("inf")], [-1.0]):
        with pytest.raises(ValueError):
            latency_percentiles(samples)


def test_only_committed_offsets_for_every_partition_prove_drain() -> None:
    target = {"groceries": {"0": 4, "1": 3}, "household": {"0": 2}}
    assert not offsets_drained({}, target)
    assert not offsets_drained({"groceries": {"0": 4, "1": 2}}, target)
    assert not offsets_drained({"groceries": {"0": 4, "1": 3}}, target)
    assert offsets_drained({"groceries": {"0": 5, "1": 3}, "household": {"0": 2}}, target)
    assert not offsets_drained({}, {})


def test_stats_preserve_cpu_and_convert_memory_without_fabricating_samples() -> None:
    assert parse_stats(json.dumps({
        "Name": "spark", "CPUPerc": "120.5%", "MemUsage": "1.5GiB / 2GiB",
    })) == {"spark": {"cpu_percent": 120.5, "memory_bytes": 1.5 * 1024**3}}
    assert parse_stats("") == {}
    with pytest.raises(ValueError):
        parse_stats('{"Name":"spark","CPUPerc":"1%","MemUsage":"unknown"}')


def test_fixture_marks_fictional_events_and_late_observation_is_between_batches() -> None:
    batches, late = live_fixture_batches(DEFAULT_FIXTURES_DIR)
    assert all(row["event"]["is_synthetic"] for batch in batches for row in batch)
    assert batches[0][0]["event"]["observed_at"] < late["event"]["observed_at"]
    assert late["event"]["observed_at"] < batches[1][0]["event"]["observed_at"]
    assert late["event"]["weight_raw"] == batches[0][0]["event"]["weight_raw"]
    assert late["event"]["source_sha256"] != batches[0][0]["event"]["source_sha256"]
    original = json.loads((DEFAULT_FIXTURES_DIR / "valid_units_and_multipacks.json").read_text())
    assert original["batches"][0][0]["event"]["is_synthetic"] is False


def test_resource_sampler_records_peaks_and_missing_measurements(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    sampler = ResourceSampler()
    monkeypatch.setattr("services.streaming.live_validation._compose", lambda *args: "one\n")

    def stats(*args: Any, **kwargs: Any) -> Any:
        sampler.stop_event.set()
        return SimpleNamespace(stdout=json.dumps({
            "Name": "spark", "CPUPerc": "30%", "MemUsage": "512MiB / 2GiB",
        }))

    monkeypatch.setattr("services.streaming.live_validation.subprocess.run", stats)
    sampler.thread.start()
    sampler.thread.join(2)
    measured = sampler.finish()
    assert measured["samples"] == 1
    assert measured["sampled_aggregate_peak_memory_bytes"] == 512 * 1024**2
    assert measured["sampled_aggregate_peak_cpu_percent"] == 30
    assert measured["sampling_failed"] is False


def test_spark_failure_diagnostics_only_return_measured_safe_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    monkeypatch.setattr("services.streaming.live_validation._compose", lambda *args: "spark-id")
    monkeypatch.setattr(
        "services.streaming.live_validation.subprocess.run",
        lambda *a, **kw: SimpleNamespace(stdout=json.dumps({
            "OOMKilled": True, "ExitCode": 137, "Running": False,
            "Error": "excluded connection diagnostics",
        })),
    )
    assert spark_process_state() == {"OOMKilled": True, "ExitCode": 137, "Running": False}
    monkeypatch.setattr("services.streaming.live_validation._compose", lambda *args: "")
    with pytest.raises(RuntimeError):
        spark_process_state()


def test_snapshot_excludes_surrogate_ids_and_includes_package_history() -> None:
    class Connection:
        def execute(self, query: str) -> Any:
            assert "package_version_id" not in query
            return self

        def fetchall(self) -> list[tuple[str]]:
            return [("row",)]

    assert postgres_snapshot(Connection()) == {
        "observations": [("row",)], "packages": [("row",)],
    }


def test_batch_reference_uses_single_batch_and_cleans_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.test_streaming_stack_validation import _install_fake_probe_drivers

    _install_fake_probe_drivers(monkeypatch)
    calls: list[str] = []

    class Connection:
        def execute(self, query: Any, *args: Any) -> Any:
            calls.append(str(query))
            return self

        def fetchall(self) -> list[Any]:
            return []

    monkeypatch.setattr(
        "services.streaming.processor.process_batch",
        lambda rows, *args, **kwargs: (len(rows), 0),
    )
    assert batch_reference(Connection(), [], DEFAULT_POSTGRES_DIR) == {
        "observations": [], "packages": [],
    }
    assert "SET search_path TO public" in calls
    assert any("DROP SCHEMA" in query for query in calls)


def test_failed_live_run_keeps_stages_false_and_writes_artifacts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.delenv("STREAM_VALIDATION_ISOLATED", raising=False)
    report = validate_live_stack(DEFAULT_FIXTURES_DIR, DEFAULT_POSTGRES_DIR)
    assert report["complete_live_services_verified"] is False
    assert report["resources"] is None
    assert report["stages"]["spark_streaming"]["status"] == "not_run"
    assert "kafka_round_trip" in report["services_not_tested"]
    assert "error_type" in report["stages"]["kafka_round_trip"]
    write_live_report(report, tmp_path)
    assert json.loads((tmp_path / "result.json").read_text()) == report
    assert "not_run" in (tmp_path / "summary.md").read_text()
    monkeypatch.setattr("services.streaming.live_validation.validate_live_stack", lambda *a: report)
    assert main(["--mode", "live", "--output-dir", str(tmp_path)]) == 1


def test_live_fixture_through_spark_raw_boundary_persists_all_seven_events() -> None:
    from types import SimpleNamespace

    from services.streaming.events import normalize_fields
    from services.streaming.processor import KafkaRecord, process_batch
    from services.streaming.sinks import CassandraSink, RedisFeatureSink
    from services.streaming.validate_stack import (
        _MemoryCassandra,
        _MemoryDatabase,
        _MemoryDeadLetters,
        _MemoryRedis,
    )

    batches, late = live_fixture_batches(DEFAULT_FIXTURES_DIR)
    db, dead = _MemoryDatabase(), _MemoryDeadLetters()
    cassandra, redis = CassandraSink(_MemoryCassandra()), RedisFeatureSink(_MemoryRedis())
    for batch in batches:
        rows = [SimpleNamespace(
            raw=json.dumps(row["event"]), topic=row["topic"], partition=0, offset=i,
            normalized=normalize_fields(row["event"]["weight_raw"], row["event"]["shelf_price"]),
            event=None,
        ) for i, row in enumerate(batch)]
        records = (KafkaRecord(row.raw, row.topic, row.partition, row.offset) for row in rows)
        result = process_batch(records, db, cassandra, redis, dead, True)
        assert result == (len(rows), 0)
    assert len(db.observations) == 7
    assert dead.records == []
    assert late["event"]["retailer"] == late["event"]["region"] == "synthetic"


def test_diagnostics_keep_counts_but_never_arbitrary_reason_or_raw_payload() -> None:
    from services.streaming.live_validation import dead_letter_counts, record_row_counts

    values = [json.dumps({"reason": reason, "raw_value": "private-payload"}).encode()
              for reason in ("invalid_contract", "invalid_contract", "private-payload")]
    values.extend([b"broken", b"[]"])
    report = new_live_report()
    record_row_counts(report, "initial_0", 3, 0)
    report["dead_letter_reasons"] = dead_letter_counts(values)
    assert report["row_counts"] == {"initial_0": {"expected": 3, "actual": 0}}
    assert report["dead_letter_reasons"] == {"invalid_contract": 2, "unknown": 3}
    assert "private-payload" not in json.dumps(report)
