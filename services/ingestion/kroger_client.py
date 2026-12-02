"""Kroger Developer API client ported to raw-landing and Kafka publishing.

Preserves OAuth2 client-credentials authentication, 1-indexed pagination, mid-crawl 401
token refresh, and raw payload landing before any downstream processing.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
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
    ) -> tuple[list[dict[str, Any]], bool]:
        """Fetch paginated products for one category.

        Returns `(products, token_expired)` so the caller can refresh on HTTP 401.
        """
        headers = {"Authorization": f"Bearer {token}"}
        products: list[dict[str, Any]] = []
        token_expired = False

        for page in range(max_pages):
            params: dict[str, str | int] = {
                "filter.term": category,
                "filter.limit": page_size,
                "filter.start": page * page_size + 1,
            }
            response = self._client.get(PRODUCTS_URL, headers=headers, params=params)
            if response.status_code == 401:
                token_expired = True
                break
            response.raise_for_status()
            batch = response.json().get("data", [])
            products.extend(batch)
            if len(batch) < page_size:
                break

        return products, token_expired

    def crawl_and_land(
        self,
        raw_dir: Path,
        categories: tuple[str, ...] = CATEGORIES,
    ) -> list[tuple[str, list[dict[str, Any]], RawLandingRecord]]:
        """Crawl each category, refresh token on 401, and persist raw JSON before publishing."""
        token = self.fetch_token()
        results: list[tuple[str, list[dict[str, Any]], RawLandingRecord]] = []

        for category in categories:
            products, expired = self.fetch_category(token, category)
            if expired:
                token = self.fetch_token()
                products, _ = self.fetch_category(token, category)

            raw_bytes = json.dumps(products, separators=(",", ":")).encode("utf-8")
            landing = save_raw_payload(
                raw_dir=raw_dir,
                source="kroger",
                url=PRODUCTS_URL,
                params={"filter.term": category},
                body=raw_bytes,
                meta={"category": category, "product_count": len(products)},
            )
            results.append((category, products, landing))

        return results
