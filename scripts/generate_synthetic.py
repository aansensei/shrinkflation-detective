"""Generate a labeled fictional corpus under data/synthetic."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

# Direct script execution places scripts, rather than the repository root, on sys.path.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.ml.synthetic.config import SyntheticConfig
from services.ml.synthetic.emit import write_dataset
from services.ml.synthetic.generator import generate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--num-skus", type=int, default=100)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--start-date", type=date.fromisoformat, default=date(2026, 1, 1))
    parser.add_argument("--plain-shrinks", action="store_true")
    args = parser.parse_args()
    config = SyntheticConfig(
        seed=args.seed,
        num_skus=args.num_skus,
        days=args.days,
        start_date=args.start_date,
        promo_rate=0 if args.plain_shrinks else 0.35,
        fake_sale_rate=0 if args.plain_shrinks else 0.2,
        macro_shift_rate=0 if args.plain_shrinks else 0.25,
    )
    label = "plain" if args.plain_shrinks else "mixed"
    output = (
        Path(__file__).resolve().parents[1] / "data" / "synthetic" / f"seed-{args.seed}-{label}"
    )
    counts = write_dataset(generate(config), output)
    print(" ".join(f"{key}={value}" for key, value in counts.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
