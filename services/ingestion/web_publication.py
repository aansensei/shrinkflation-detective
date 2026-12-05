"""Check that a static release contains the real snapshot produced for this build."""

from __future__ import annotations

import argparse
from pathlib import Path

from services.ingestion.web_catalog import PublicCatalog


def verify_web_export(snapshot: Path, site: Path) -> PublicCatalog:
    """Reject empty, sample or substituted data and missing EN/VI shopping pages.

    The existing catalog contract checks the exported schema. Byte equality keeps
    the static build from substituting an older snapshot after a successful export.
    This check does not claim that reported observations are live shelf prices.
    """
    original = snapshot.read_bytes()
    catalog = PublicCatalog.model_validate_json(original)
    if not catalog.observations:
        raise ValueError("The public snapshot must contain real observations")
    published = site / "data/open-prices.json"
    if not published.is_file() or published.read_bytes() != original:
        raise ValueError("The static release does not contain the exported snapshot")
    for route in ("shop", "vi/shop"):
        if not (site / route / "index.html").is_file():
            raise ValueError(f"The static release is missing a shopping route: {route}")
    return catalog


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path,
                        default=Path("apps/web/public/data/open-prices.json"))
    parser.add_argument("--site", type=Path, default=Path("apps/web/out"))
    args = parser.parse_args()
    catalog = verify_web_export(args.snapshot, args.site)
    print(f"Verified {len(catalog.observations)} real observations and both shopping routes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
