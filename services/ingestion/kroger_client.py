"""Location-aware Kroger crawling with local observation envelopes."""

from __future__ import annotations

import json
import os
import warnings
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from services.ingestion.raw_landing import RawLandingRecord, save_raw_payload

TOKEN_URL = "https://api.kroger.com/v1/connect/oauth2/token"
PRODUCTS_URL = "https://api.kroger.com/v1/products"
PAGE_SIZE = 50
MAX_PAGES = 5

CATEGORIES: tuple[str, ...] = (
    "snacks",
    "dairy",
    "beverages",
    "household",
    "personal care",
)


def parse_location_ids(value: str | None) -> tuple[str, ...]:
    """Preserve leading zeros and order while removing blanks and duplicates."""
    return tuple(dict.fromkeys(part.strip() for part in (value or "").split(",") if part.strip()))


@dataclass(frozen=True)
class KrogerCredentials:
    client_id: str
    client_secret: str

    @classmethod
    def from_env(cls) -> KrogerCredentials:
        client_id = os.getenv("KROGER_CLIENT_ID", "").strip()
        client_secret = os.getenv("KROGER_CLIENT_SECRET", "").strip()
        if not client_id or not client_secret:
            raise RuntimeError("KROGER_CLIENT_ID and KROGER_CLIENT_SECRET must be set")
        return cls(client_id=client_id, client_secret=client_secret)


class KrogerClient:
    """HTTP client for Kroger product catalog ingestion."""

    def __init__(
        self,
        credentials: KrogerCredentials,
        http_client: httpx.Client | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self._credentials = credentials
        self._client = http_client or httpx.Client(timeout=timeout_seconds)
        self.failed_batches = 0

    def close(self) -> None:
        self._client.close()

    def fetch_token(self) -> str:
        """Exchange client credentials for a short-lived product.compact bearer token."""
        response = self._client.post(
            TOKEN_URL,
            data={"grant_type": "client_credentials", "scope": "product.compact"},
            auth=(self._credentials.client_id, self._credentials.client_secret),
        )
        response.raise_for_status()
        payload = response.json()
        return str(payload["access_token"])

    def fetch_category(
        self,
        token: str,
        category: str,
        page_size: int = PAGE_SIZE,
        max_pages: int = MAX_PAGES,
        location_id: str | None = None,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Fetch paginated products for one category.

        Returns `(products, token_expired)` so the caller can refresh on HTTP 401.
        """
        if page_size < 1 or max_pages < 1:
            raise ValueError("Pagination bounds must be positive")
        headers = {"Authorization": f"Bearer {token}"}
        products: list[dict[str, Any]] = []
        token_expired = False

        for page in range(max_pages):
            params: dict[str, str | int] = {
                "filter.term": category,
                "filter.limit": page_size,
                "filter.start": page * page_size + 1,
            }
            if location_id is not None:
                params["filter.locationId"] = location_id
            response = self._client.get(PRODUCTS_URL, headers=headers, params=params)
            if response.status_code == 401:
                token_expired = True
                break
            response.raise_for_status()
            batch = response.json().get("data", [])
            if not isinstance(batch, list) or any(not isinstance(p, dict) for p in batch):
                raise ValueError("Product response data must be a list of objects")
            products.extend(batch)
            if len(batch) < page_size:
                break

        return products, token_expired

    def crawl_and_land(
        self,
        raw_dir: Path,
        categories: tuple[str, ...] = CATEGORIES,
    ) -> list[tuple[str, list[dict[str, Any]], RawLandingRecord]]:
        """Return landed batches using the existing tuple interface."""
        return list(self.iter_crawl_and_land(raw_dir, categories))

    def iter_crawl_and_land(
        self,
        raw_dir: Path,
        categories: tuple[str, ...] = CATEGORIES,
    ) -> Iterator[tuple[str, list[dict[str, Any]], RawLandingRecord]]:
        """Yield each landed category so a caller can commit it immediately.

        Failed HTTP batches are counted and omitted. Partial responses from an
        expired token are discarded, and the category is retried once in full.
        """
        self.failed_batches = 0
        locations = parse_location_ids(os.getenv("KROGER_LOCATION_IDS"))
        if not locations:
            warnings.warn(
                "KROGER_LOCATION_IDS is missing or empty; crawling without store context. "
                "Prices may be absent.",
                UserWarning,
                stacklevel=2,
            )
        token = self.fetch_token()
        for location_id in locations or (None,):
            region = f"kroger:{location_id}" if location_id else "unknown"
            for category in categories:
                try:
                    products, expired = self.fetch_category(
                        token, category, location_id=location_id
                    )
                    if expired:
                        token = self.fetch_token()
                        products, expired = self.fetch_category(
                            token, category, location_id=location_id
                        )
                    if expired:
                        self.failed_batches += 1
                        continue
                except (httpx.HTTPError, ValueError):
                    self.failed_batches += 1
                    continue

                now = datetime.now(UTC)
                envelope = {
                    "source": "kroger",
                    "region": region,
                    "category": category,
                    "fetched_at": now.isoformat(),
                    "products": products,
                }
                raw_bytes = json.dumps(envelope, separators=(",", ":")).encode("utf-8")
                params: dict[str, Any] = {"filter.term": category}
                if location_id:
                    params["filter.locationId"] = location_id
                landing = save_raw_payload(
                    raw_dir=raw_dir,
                    source="kroger",
                    url=PRODUCTS_URL,
                    params=params,
                    body=raw_bytes,
                    meta={"category": category, "product_count": len(products), "region": region},
                    now=now,
                )
                yield category, products, landing
