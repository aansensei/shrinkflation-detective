"""CLI wrapper for the Spark 3.5.3 local polyglot stream."""

from __future__ import annotations

import os
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.streaming.spark_jobs import run_kafka_to_polyglot_stream


def main() -> int:
    prefix = os.getenv("KAFKA_TOPIC_PREFIX", "")
    try:
        run_kafka_to_polyglot_stream(
            os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
            [prefix + topic for topic in ("groceries", "household", "personal-care")],
            os.getenv("STREAM_CHECKPOINT_DIR", "/opt/checkpoints/polyglot"),
        )
        return 0
    except Exception:
        print("Streaming failed. Check service health, migrations and connector compatibility.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
