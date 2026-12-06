"""Run the bounded, read-only ML training readiness assessment."""

from __future__ import annotations

import sys
from pathlib import Path

# Direct script execution places scripts, rather than the repository root, on sys.path.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.ml.readiness import main

if __name__ == "__main__":
    raise SystemExit(main())
