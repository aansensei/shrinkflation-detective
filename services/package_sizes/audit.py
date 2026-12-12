"""Flag written-form risks for text review, without assigning owner verdicts."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import Counter
from dataclasses import asdict, fields
from pathlib import Path

from services.package_sizes.events import PackageSizeEvent
from services.package_sizes.parser import parse_size_candidates

AUDIT_CLASSES = (
    "compound_imperial",
    "multipack_or_count",
    "fractions",
    "net_drained",
    "several_amounts",
    "dimension_tokens_changed",
    "contradictory_forms",
)


def flag_written_forms(event: PackageSizeEvent) -> list[str]:
    """Return overlapping suspect classes; a flag does not prove a false event."""
    raw = (event.package_weight_before, event.package_weight_after)
    candidates = [parse_size_candidates(text) for text in raw]
    flags: list[str] = []
    patterns = {
        "compound_imperial": r"\b(?:lbs?|lbr|pounds?|quarts?|qts?|pints?|pts?)\b",
        "multipack_or_count": (
            r"\b(?:ct|count|packs?|pk|rolls?|pieces?|cans?|bottles?|cups?|pouches)\b"
            r"|\d\s*[x\u00d7]\s*\d"
        ),
        "fractions": r"\d\s*/\s*\d",
        "net_drained": r"\b(?:net|drain\w*)\b",
    }
    for name, pattern in patterns.items():
        if any(re.search(pattern, text, re.I) for text in raw):
            flags.append(name)
    # Raw number tokens also catch declarations the parser cannot recognize.
    if any(len(re.findall(r"\d+(?:\.\d+)?", text)) > 1 for text in raw):
        flags.append("several_amounts")
    if {c.base_unit for c in candidates[0]} != {c.base_unit for c in candidates[1]}:
        flags.append("dimension_tokens_changed")
    for forms in candidates:
        for unit in ("g", "ml", "ct"):
            values = [c.value for c in forms if c.base_unit == unit]
            if values and max(values) / min(values) > 1.05:
                flags.append("contradictory_forms")
                return flags
    return flags


def audit_primary_events(events: list[PackageSizeEvent]) -> dict:
    """List every primary event and its raw strings so unflagged coverage is visible."""
    rows = [{**asdict(event), "flags": flag_written_forms(event)} for event in events]
    counts = Counter(flag for row in rows for flag in row["flags"])
    return {
        "status": "machine_text_audit_not_precision",
        "total_events": len(events),
        "flagged_events": sum(bool(row["flags"]) for row in rows),
        "classes": {
            name: {
                "count": counts[name],
                "event_ids": [row["event_id"] for row in rows if name in row["flags"]],
            }
            for name in AUDIT_CLASSES
        },
        "events": rows,
    }


def main(argv: list[str] | None = None) -> int:
    """Audit a rebuilt local study database without opening or changing any grading sheet."""
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(
        description="Flag raw package size declarations for text review."
    )
    parser.add_argument(
        "--sqlite", type=Path, default=root / "data/package_sizes/fdc_package_sizes.sqlite3"
    )
    parser.add_argument("--output", type=Path, default=root / "handoff/focus/machine_audit.json")
    args = parser.parse_args(argv)
    with sqlite3.connect(args.sqlite.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        events = [
            PackageSizeEvent(**{field.name: row[field.name] for field in fields(PackageSizeEvent)})
            for row in connection.execute(
                "SELECT * FROM fdc_package_size_events ORDER BY event_id",
            )
        ]
    payload = audit_primary_events(events)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"text audit: events={payload['total_events']} flagged={payload['flagged_events']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
