"""Read-only live release and browser smoke checks without model or content writes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from services.ingestion.web_catalog import PublicCatalog
from services.ingestion.web_publication import PUBLIC_ROUTES, ReleaseManifest
from services.ml.macro_bridge.interface import ensure_utc

DEFAULT_URL = "https://aansensei.dev/shrinkflation-detective"


def validate_release(
    manifest: dict,
    snapshot: bytes,
    *,
    now: datetime | None = None,
    expected_run_id: str | None = None,
) -> str:
    """Bind real catalog bytes to fresh trusted provenance, allowing a newer deployment."""
    clock = ensure_utc(now or datetime.now(UTC))
    release = ReleaseManifest.model_validate(manifest)
    if release.repository != "aansensei/shrinkflation-detective" or release.source_ref != "main":
        raise ValueError("Release is not from trusted main")
    if not re.fullmatch(r"[0-9a-f]{40}", release.source_sha):
        raise ValueError("Release source SHA is invalid")
    if not release.publication_run_id or not release.publication_run_id.isdigit():
        raise ValueError("Release publication ID is missing")
    for downloaded in (release.published_at, release.snapshot.generated_at):
        age = clock - ensure_utc(downloaded)
        if age < timedelta(0) or age > timedelta(hours=72):
            raise ValueError("Release or snapshot clock is future or older than 72 hours")
    if not {route or "/" for route in PUBLIC_ROUTES}.issubset(release.routes_verified):
        raise ValueError("Release lacks required bilingual route verification")
    if len(snapshot) != release.snapshot.bytes or (
        hashlib.sha256(snapshot).hexdigest() != release.snapshot.sha256
    ):
        raise ValueError("Live snapshot differs from release manifest")
    document = json.loads(snapshot)
    if document.get("is_sample") is not False:
        raise ValueError("Live catalog must explicitly contain real data")
    catalog = PublicCatalog.model_validate(document)
    if not catalog.observations or not catalog.history.series:
        raise ValueError("Live observations and histories must be nonempty")
    if len(catalog.observations) != release.snapshot.published_observations:
        raise ValueError("Live observation count differs from manifest")
    if len(catalog.history.series) != release.snapshot.history_series:
        raise ValueError("Live history count differs from manifest")
    if expected_run_id is not None:
        if not expected_run_id.isdigit() or int(expected_run_id) < 1:
            raise ValueError("Expected publication run ID must be positive")
        if int(release.publication_run_id) < int(expected_run_id):
            raise ValueError("Expected publication has not reached the live site")
        if int(release.publication_run_id) > int(expected_run_id):
            return "superseded"
    return "current"


def browser_smoke(base_url: str, artifact_dir: Path) -> int:
    """Exercise original story, loupe, locale navigation, findings and real histories."""
    from playwright.sync_api import expect, sync_playwright

    root = base_url.rstrip("/")
    own_origin = urlsplit(root).netloc
    artifact_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(
            headless=True,
            executable_path=os.getenv("SD_BROWSER_EXECUTABLE") or None,
        )
        try:
            for width in (402, 1440):
                for locale in ("en", "vi"):
                    context = browser.new_context(
                        viewport={"width": width, "height": 900},
                        reduced_motion="reduce",
                    )
                    theme = "dark" if width == 1440 else "light"
                    context.add_init_script(f"localStorage.setItem('sd-theme', '{theme}')")
                    page = context.new_page()
                    page.set_default_timeout(20000)
                    failures: list[str] = []
                    page.on("pageerror", lambda error, issues=failures: issues.append(str(error)))
                    page.on(
                        "response",
                        lambda response, issues=failures: (
                            issues.append(f"HTTP {response.status}: {urlsplit(response.url).path}")
                            if response.status >= 400
                            and urlsplit(response.url).netloc == own_origin
                            else None
                        ),
                    )
                    prefix = "/vi" if locale == "vi" else ""
                    try:
                        response = page.goto(root + prefix + "/", wait_until="networkidle")
                        if response is None or response.status != 200:
                            raise ValueError("Overview did not return HTTP 200")
                        expect(page.locator("html")).to_have_attribute("data-theme", theme)
                        expect(page.locator("#story")).to_be_visible()
                        slider = page.locator('#story input[type="range"]')
                        slider.fill("100")
                        slider.dispatch_event("input")
                        expect(page).to_have_url(re.compile(r"bowl=100"))
                        other = "vi" if locale == "en" else "en"
                        page.locator(f'header.site-head a[hreflang="{other}"]').click()
                        other_prefix = "/vi" if locale == "en" else ""
                        page.wait_for_url(
                            re.compile("^" + re.escape(root + other_prefix + "/") + r"(?:[?#].*)?$")
                        )
                        page.goto(root + prefix + "/#shelf", wait_until="networkidle")
                        jumps = page.locator('#shelf [role="group"] button')
                        expect(jumps).to_have_count(6)
                        titles = set()
                        for index in range(6):
                            jumps.nth(index).click()
                            expect(jumps.nth(index)).to_have_attribute("aria-pressed", "true")
                            titles.add(page.locator("#verified-case-evidence h3").inner_text())
                        if len(titles) != 6:
                            raise ValueError("Loupe did not reveal all six original cases")
                        if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
                            raise ValueError("Overview overflows horizontally")
                        page.screenshot(path=str(artifact_dir / f"{locale}-{width}-shelf.png"))
                        page.locator('#overview-explore a[href*="/findings"]').click()
                        expect(page.locator("#headline-sizes")).to_be_visible()
                        expect(page.locator('[data-study-trend-limit="true"]')).to_have_count(1)
                        page.goto(root + prefix + "/history/", wait_until="networkidle")
                        expect(page.locator("#real-ledger")).to_be_visible()
                        if failures:
                            raise ValueError("; ".join(failures[:5]))
                        count += 1
                    except Exception:
                        page.screenshot(path=str(artifact_dir / f"{locale}-{width}-failure.png"))
                        raise
                    finally:
                        context.close()
        finally:
            browser.close()
    return count


def check_site(base_url: str, *, expected_run_id: str | None, artifact_dir: Path) -> dict:
    """Read deployed provenance and run the bounded browser check against those live bytes."""
    root = base_url.rstrip("/")
    with httpx.Client(
        timeout=30,
        follow_redirects=True,
        headers={"Cache-Control": "no-cache"},
    ) as client:
        manifest_response = client.get(root + "/data/release-manifest.json")
        manifest_response.raise_for_status()
        manifest = manifest_response.json()
        snapshot = client.get(root + "/data/open-prices.json")
        snapshot.raise_for_status()
    status = validate_release(manifest, snapshot.content, expected_run_id=expected_run_id)
    count = browser_smoke(root, artifact_dir)
    return {
        "status": "passed",
        "release_relation": status,
        "browser_contexts": count,
        "publication_run_id": manifest["publication_run_id"],
        "source_sha": manifest["source_sha"],
        "snapshot_sha256": hashlib.sha256(snapshot.content).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_URL)
    parser.add_argument("--expected-run-id", default=None)
    parser.add_argument("--artifact-dir", type=Path, default=Path("data/automation/web"))
    args = parser.parse_args()
    args.artifact_dir.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            report = check_site(
                args.base_url,
                expected_run_id=args.expected_run_id,
                artifact_dir=args.artifact_dir,
            )
            break
        except Exception as exc:
            report = {"status": "failed", "attempt": attempt + 1, "error": str(exc)}
            if attempt < 2:
                time.sleep(10)
    (args.artifact_dir / "web-health.json").write_text(
        json.dumps(report, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
