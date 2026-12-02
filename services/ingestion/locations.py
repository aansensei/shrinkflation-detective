"""Bounded store discovery through Kroger's Locations endpoint."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import httpx

from services.ingestion.kroger_client import KrogerClient, KrogerCredentials

LOCATIONS_URL = "https://api.kroger.com/v1/locations"


def find_location_ids(
    client: httpx.Client, token: str, zip_code: str, limit: int = 10
) -> list[str]:
    """Find unique location IDs near a five-digit ZIP, without inventing scopes."""
    if len(zip_code) != 5 or not zip_code.isascii() or not zip_code.isdigit():
        raise ValueError("ZIP code must contain five ASCII digits")
    if limit < 1:
        raise ValueError("Location limit must be positive")
    response = client.get(
        LOCATIONS_URL,
        headers={"Authorization": f"Bearer {token}"},
        params={"filter.zipCode.near": zip_code, "filter.limit": limit},
    )
    response.raise_for_status()
    return list(
        dict.fromkeys(
            str(row["locationId"]) for row in response.json()["data"] if row.get("locationId")
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip_code")
    parser.add_argument("--output", type=Path, default=Path("raw_data/location_ids.json"))
    args = parser.parse_args()
    try:
        with httpx.Client(timeout=20.0) as http:
            client = KrogerClient(KrogerCredentials.from_env(), http_client=http)
            ids = find_location_ids(http, client.fetch_token(), args.zip_code)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(ids) + "\n", encoding="utf-8")
            print(f"locations={len(ids)}")
        return 0
    except Exception:
        print("Location discovery failed. Check credentials, ZIP and API access.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
