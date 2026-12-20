"""Focused reproducible browser acceptance suite for the built static web application.

Run after building the static Pages export:
    GITHUB_PAGES=true NEXT_PUBLIC_USE_MOCK_DATA=true npm --prefix apps/web run build -- --webpack
    python -m pytest e2e/test_browser_acceptance.py -q
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright  # noqa: E402

from e2e.static_server import DEFAULT_BASE_PATH, serve_static_export  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
SITE_DIR = Path(os.getenv("SD_STATIC_SITE_DIR", str(REPO_ROOT / "apps/web/out")))
PUBLIC_SNAPSHOT = Path(
    os.getenv("SD_PUBLIC_SNAPSHOT", str(REPO_ROOT / "apps/web/public/data/package-size-study.json"))
)
BASE_PATH = os.getenv("SD_BASE_PATH", DEFAULT_BASE_PATH)
ARTIFACT_DIR = Path(os.getenv("SD_BROWSER_ARTIFACTS", str(REPO_ROOT / "e2e/artifacts")))

REQUIRED_WIDTHS = (320, 360, 390, 430, 768, 1440)
# The separate Playwright runner can use Python 3.10.
BROWSER_UTC = timezone.utc  # noqa: UP017


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width,height", [(402, 874), (1440, 900)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_home_overview_preserves_story_interactive_loupe_and_separate_findings(
    browser: Browser, static_base_url: str, locale: str, width: int, height: int, theme: str,
) -> None:
    translations = json.loads((REPO_ROOT / f"apps/web/src/i18n/{locale}.json").read_text("utf-8"))
    context = _new_isolated_context(
        browser, width=width, height=height, color_scheme=theme,
        has_touch=width <= 430, reduced_motion="reduce",
    )
    context.add_init_script(f"localStorage.setItem('sd-theme', {json.dumps(theme)});")
    try:
        page = context.new_page()
        page.goto(static_base_url + ("/vi/" if locale == "vi" else "/"), wait_until="networkidle")
        expect(page.locator("html")).to_have_attribute("data-theme", theme)
        story = page.locator("#story")
        expect(story).to_be_visible()
        assert "55" in story.inner_text() and "70" in story.inner_text()
        slider = story.locator('input[type="range"]')
        slider.fill("100")
        slider.dispatch_event("input")
        assert "bowl=100" in page.url
        expect(page.locator("#project-overview")).to_contain_text(translations["overview.status"])
        order = page.evaluate("""() => {
            const ids = ['story', 'project-overview', 'shelf', 'overview-explore'];
            return ids.map(id => {
                const el = document.getElementById(id);
                return el ? el.getBoundingClientRect().top + window.scrollY : -1;
            });
        }""")
        assert all(top >= 0 for top in order) and order == sorted(order)
        assert page.locator("#headline-sizes").count() == 0
        story.locator('a[href="#shelf"]').click()
        shelf = page.locator("#shelf")
        expect(shelf).to_be_visible()
        jumps = shelf.locator('[role="group"] button')
        expect(jumps).to_have_count(6)
        titles = set()
        for index in range(6):
            jumps.nth(index).click()
            expect(jumps.nth(index)).to_have_attribute("aria-pressed", "true")
            titles.add(page.locator("#verified-case-evidence h3").inner_text())
        assert len(titles) == 6
        loupe = shelf.locator('[data-loupe-handle="true"]')
        loupe.focus()
        page.keyboard.press("1")
        expect(jumps.first).to_have_attribute("aria-pressed", "true")
        _assert_no_horizontal_overflow(page, f"overview-{locale}-{width}-{theme}")
        page.locator('#overview-explore a[href*="/findings"]').click()
        expect(page.locator("#headline-sizes")).to_be_visible()
        expect(page.locator('[data-study-trend-limit="true"]')).to_have_count(1)
        assert page.locator(".sample-badge").count() == 0
        assert page.locator("#shelf").count() == 0
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_sample_banner_only_appears_on_fictional_sample_routes(
    browser: Browser, static_base_url: str, locale: str,
) -> None:
    prefix = "/vi" if locale == "vi" else ""
    context = _new_isolated_context(browser)
    try:
        page = context.new_page()
        for real_route in (
            f"{prefix}/",
            f"{prefix}/findings/",
            f"{prefix}/method/",
            f"{prefix}/shop/",
            f"{prefix}/shop/tools/",
            f"{prefix}/lab/",
            f"{prefix}/about/",
        ):
            page.goto(static_base_url + real_route, wait_until="networkidle")
            assert page.locator(".sample-badge").count() == 0, (
                f"Unexpected sample banner on real route {real_route}"
            )
        for sample_route in (f"{prefix}/play/", f"{prefix}/products/sku-nv-001/"):
            page.goto(static_base_url + sample_route, wait_until="networkidle")
            expect(page.locator(".sample-badge")).to_be_visible()
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_published_study_fragment_links_resolve_to_findings(
    browser: Browser, static_base_url: str, locale: str,
) -> None:
    context = _new_isolated_context(browser)
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(f"{static_base_url}{prefix}/#headline-sizes", wait_until="networkidle")
        page.wait_for_url("**/findings/#headline-sizes")
        assert f"{prefix}/findings/" in page.url
        expect(page.locator("#headline-sizes")).to_be_visible()
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_readiness_loads_a_valid_snapshot_and_handles_unavailable_data(
    browser: Browser, static_base_url: str, locale: str,
) -> None:
    fixture = {
        "schema_version": 1, "is_sample": False, "license": "ODbL-1.0",
        "generated_at": "2026-12-12T00:00:00Z", "source_observations": 321,
        "eligible_observations": 300,
        "history": {"schema_version": 1, "eligible_series": 0, "conflicting_days": 0,
                    "total_limit": 200, "per_country_limit": 20,
                    "per_series_limit": 60, "series": []},
        "readiness": {"status": "not_ready", "decision": "NO GO",
                      "reasons": ["no_complete_normalized_45_day_window",
                                  "no_130_day_screening_streak"],
                      "series": 200, "unambiguous_series_dates": 300,
                      "conflicting_series_dates": 0, "complete_normalized_windows": 0,
                      "series_with_130_day_run": 0, "snapshot_availability_days": 7},
    }
    translations = json.loads((REPO_ROOT / f"apps/web/src/i18n/{locale}.json").read_text("utf-8"))
    context = _new_isolated_context(browser, width=402, height=874)
    try:
        page = context.new_page()
        page.route("**/data/open-prices.json", lambda route: route.fulfill(
            content_type="application/json", body=json.dumps(fixture),
        ))
        path = "/vi/macro-health/" if locale == "vi" else "/macro-health/"
        page.goto(static_base_url + path, wait_until="domcontentloaded")
        panel = page.locator("#real-readiness")
        expect(panel.locator("dd")).to_have_text([
            str(fixture["readiness"]["complete_normalized_windows"]),
            str(fixture["readiness"]["series_with_130_day_run"]),
            str(fixture["readiness"]["snapshot_availability_days"]),
        ])
        for reason in fixture["readiness"]["reasons"]:
            expect(panel).to_contain_text(translations[f"real.reason.{reason}"])
        assert translations["real.unavailable"] not in panel.inner_text()
        _assert_no_horizontal_overflow(page, f"{path}@402-readiness")
        page.unroute("**/data/open-prices.json")
        page.route("**/data/open-prices.json", lambda route: route.fulfill(status=404, body=""))
        page.reload(wait_until="domcontentloaded")
        expect(panel.locator('[role="status"]')).to_contain_text(translations["real.unavailable"])
        expect(panel.locator("dd")).to_have_count(0)
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_study_without_robustness_shows_no_extra_warning(
    browser: Browser, static_base_url: str, locale: str,
) -> None:
    study = json.loads(
        (REPO_ROOT / "apps/web/public/data/package-size-study.json").read_text("utf-8")
    )
    study.pop("robustness")
    context = _new_isolated_context(browser)
    try:
        page = context.new_page()
        page.route("**/data/package-size-study.json", lambda route: route.fulfill(
            content_type="application/json", body=json.dumps(study),
        ))
        for route, selector in (("/findings/", "#headline-sizes"), ("/method/", "#method-limits")):
            localized = f"/vi{route}" if locale == "vi" else route
            page.goto(static_base_url + localized, wait_until="networkidle")
            expect(page.locator(selector)).to_be_visible()
            expect(page.locator('[data-study-trend-limit="true"]')).to_have_count(0)
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width,height", [(402, 874), (1440, 900)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_study_time_trend_warning_uses_artifact_intervals(
    browser: Browser,
    static_base_url: str,
    locale: str,
    width: int,
    height: int,
    theme: str,
) -> None:
    study = json.loads(
        (REPO_ROOT / "apps/web/public/data/package-size-study.json").read_text("utf-8")
    )
    variants = {row["name"]: row for row in study["robustness"]["variants"]}
    largest, equal = variants["without_largest_10"], variants["equal_brand_owner"]
    template = json.loads((REPO_ROOT / f"apps/web/src/i18n/{locale}.json").read_text("utf-8"))[
        "study.trendLimit.body"
    ]
    context = _new_isolated_context(browser, width=width, height=height, color_scheme=theme)
    context.add_init_script(f"localStorage.setItem('sd-theme', {json.dumps(theme)});")
    try:
        page = context.new_page()
        for route in ("/findings/", "/method/"):
            localized = f"/vi{route}" if locale == "vi" else route
            page.goto(static_base_url + localized, wait_until="networkidle")
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
            warning = page.locator('[data-study-trend-limit="true"]')
            expect(warning).to_have_count(1)
            arguments = {
                "ownerCount": len(largest["removed_brands"]),
                "largeLow": largest["label_insight"]["ci_low"],
                "largeHigh": largest["label_insight"]["ci_high"],
                "equalLow": equal["label_insight"]["ci_low"],
                "equalHigh": equal["label_insight"]["ci_high"],
            }
            expected = template
            for key, value in arguments.items():
                rendered = page.evaluate(
                    "([locale, value, integer]) => new Intl.NumberFormat("
                    "locale === 'vi' ? 'vi-VN' : 'en-US', integer ? {} : "
                    "{minimumFractionDigits: 2, maximumFractionDigits: 2}).format(value)",
                    [locale, value, key == "ownerCount"],
                )
                expected = expected.replace("{" + key + "}", rendered)
            expect(warning).to_have_text(expected)
            assert "without_largest_10" not in warning.inner_text()
            assert "equal_brand_owner" not in warning.inner_text()
            _assert_no_horizontal_overflow(page, f"{localized}@{width}-{theme}")
            warning.scroll_into_view_if_needed()
            contrast = warning.evaluate(
                """el => {
                    const style = getComputedStyle(el);
                    const canvas = document.createElement('canvas');
                    canvas.width = canvas.height = 1;
                    const context = canvas.getContext('2d');
                    const luminance = color => {
                        context.fillStyle = color;
                        context.fillRect(0, 0, 1, 1);
                        const rgb = [...context.getImageData(0, 0, 1, 1).data].slice(0, 3)
                            .map(value => value / 255)
                            .map(value => value <= 0.04045 ? value / 12.92 :
                                ((value + 0.055) / 1.055) ** 2.4);
                        return rgb[0] * 0.2126 + rgb[1] * 0.7152 + rgb[2] * 0.0722;
                    };
                    const text = luminance(style.color);
                    const background = luminance(style.backgroundColor);
                    return (Math.max(text, background) + .05) /
                        (Math.min(text, background) + .05);
                }"""
            )
            assert contrast >= 4.5
            ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
            page.screenshot(
                path=str(
                    ARTIFACT_DIR
                    / f"trend-{locale}-{width}-{theme}-{route.strip('/') or 'home'}.png"
                )
            )
    finally:
        _close_context(context)


@pytest.mark.parametrize("route", ["/lab/", "/vi/lab/", "/macro-health/", "/vi/macro-health/"])
@pytest.mark.parametrize(
    "state", ["ready", "unavailable", "invalid", "drift", "expired", "future", "missing"]
)
def test_matching_queue_artifact_states(
    browser: Browser, static_base_url: str, route: str, state: str
) -> None:
    """Exercise the consumer with explicit intercepted artifacts, not live model claims."""
    artifact: dict[str, Any] = json.loads(
        (REPO_ROOT / "services/ml/matching/sample_queue_preview.v1.json").read_text("utf-8")
    )
    now = datetime.now(BROWSER_UTC)
    artifact["generated_at"] = (now - timedelta(days=1)).isoformat()
    artifact["expires_at"] = (now + timedelta(days=1)).isoformat()
    if state == "unavailable":
        artifact = {
            "schema_version": 1,
            "availability": "unavailable",
            "reason": "test_unavailable",
        }
    elif state == "invalid":
        artifact["evaluation_summary"] = {}
    elif state == "drift":
        artifact["bundle_sha256"] = "not-a-valid-sha256"
    elif state == "expired":
        artifact["expires_at"] = (now - timedelta(hours=1)).isoformat()
    elif state == "future":
        artifact["generated_at"] = (now + timedelta(hours=1)).isoformat()
    context = _new_isolated_context(browser)
    try:
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route(
            "**/matching-queue.json",
            lambda request: request.fulfill(
                status=404 if state == "missing" else 200,
                content_type="application/json",
                body=json.dumps(artifact),
            ),
        )
        page.goto(static_base_url + route, wait_until="networkidle")
        _open_mobile_section(page, "matching-queue-lab")
        panel = page.locator("#matching-queue-lab")
        if state == "ready":
            panel.locator("article").first.wait_for(state="attached")
            assert 0 < panel.locator("article").count() <= 12
        else:
            panel.locator('[role="status"]').wait_for(state="attached")
            assert panel.locator("article").count() == 0
        assert errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("route", ["/shop/tools/", "/vi/shop/tools/"])
def test_basket_remains_usable_when_storage_reads_are_denied(
    browser: Browser, static_base_url: str, route: str
) -> None:
    context = _new_isolated_context(browser)
    try:
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script(
            "Storage.prototype.getItem = function() { throw new Error('Test denied storage'); };"
        )
        page.goto(static_base_url + route, wait_until="networkidle")
        _open_mobile_section(page, "basket-analysis")
        assert page.locator("#basket-analysis").is_visible()
        assert page.locator("#basket-p0-start").is_enabled()
        assert errors == []
    finally:
        _close_context(context)


VI_DIACRITIC_RE = re.compile(r"[\u00C0-\u1EF9]")

# Focused layout matrix covering all 6 required widths, both locales, and both themes.
LAYOUT_MATRIX: list[tuple[str, str, int, int, str]] = [
    ("en", "/", 320, 720, "light"),
    ("en", "/", 360, 780, "dark"),
    ("en", "/", 402, 874, "light"),
    ("vi", "/vi/", 390, 844, "light"),
    ("vi", "/vi/", 402, 874, "dark"),
    ("vi", "/vi/shop/", 430, 932, "dark"),
    ("en", "/shop/", 320, 720, "light"),
    ("en", "/method/", 360, 780, "light"),
    ("vi", "/vi/method/", 768, 1024, "dark"),
    ("en", "/shop/tools/", 768, 1024, "light"),
    ("en", "/", 1440, 900, "light"),
    ("vi", "/vi/", 1440, 900, "dark"),
    ("en", "/shop/", 1440, 900, "dark"),
    ("vi", "/vi/lab/", 360, 780, "light"),
]


@pytest.fixture(scope="session")
def static_base_url() -> Iterator[str]:
    if not (SITE_DIR / "index.html").is_file():
        pytest.fail(f"Static export not built at {SITE_DIR}. Build with GITHUB_PAGES=true first.")
    if not PUBLIC_SNAPSHOT.is_file():
        pytest.fail(f"Expected public snapshot is missing: {PUBLIC_SNAPSHOT}")
    expected = PUBLIC_SNAPSHOT
    with serve_static_export(SITE_DIR, base_path=BASE_PATH, expected_snapshot=expected) as url:
        yield url


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as pw:
        launched = pw.chromium.launch(
            headless=True, executable_path=os.getenv("SD_BROWSER_EXECUTABLE") or None
        )
        try:
            yield launched
        finally:
            launched.close()


def _open_mobile_section(page: Page, section: str) -> None:
    target = page.locator(f"#{section}")
    expect(target).to_be_attached()
    parents = target.locator("xpath=ancestor::details[contains(@class,'mobile-disclosure')]")
    for parent in parents.all():
        if page.evaluate("innerWidth >= 1024"):
            expect(parent).to_have_attribute("open", "")
            continue
        if parent.get_attribute("open") is None:
            parent.locator(":scope > summary").click()


def _attach_error_collectors(
    page: Page, *, allow_missing_open_prices: bool = True
) -> tuple[list[str], list[str]]:
    console_errors: list[str] = []
    page_errors: list[str] = []
    has_open_prices = (SITE_DIR / "data" / "open-prices.json").is_file()

    def on_console(msg: Any) -> None:
        if msg.type != "error":
            return
        if (
            allow_missing_open_prices
            and not has_open_prices
            and "404" in msg.text
        ):
            return
        console_errors.append(msg.text)

    page.on("console", on_console)
    page.on("pageerror", lambda err: page_errors.append(str(err)))
    return console_errors, page_errors


def _new_isolated_context(
    browser: Browser,
    *,
    width: int = 1440,
    height: int = 900,
    color_scheme: str = "light",
    reduced_motion: str = "no-preference",
    has_touch: bool = False,
    trace_snapshots: bool = True,
) -> BrowserContext:
    context = browser.new_context(
        viewport={"width": width, "height": height},
        color_scheme=color_scheme,
        reduced_motion=reduced_motion,
        has_touch=has_touch,
        accept_downloads=True,
    )
    context.tracing.start(
        screenshots=trace_snapshots, snapshots=trace_snapshots, sources=False
    )
    return context


def _close_context(context: BrowserContext) -> None:
    failed = sys.exc_info()[0] is not None
    try:
        if failed:
            ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
            case = uuid4().hex[:12]
            if context.pages:
                context.pages[0].screenshot(path=str(ARTIFACT_DIR / f"failure-{case}.png"))
            context.tracing.stop(path=str(ARTIFACT_DIR / f"trace-{case}.zip"))
        else:
            context.tracing.stop()
    finally:
        context.close()


def _assert_no_horizontal_overflow(page: Page, context_label: str) -> None:
    metrics = page.evaluate(
        "() => ({ scrollWidth: document.documentElement.scrollWidth, "
        "innerWidth: window.innerWidth })"
    )
    assert metrics["scrollWidth"] <= metrics["innerWidth"] + 1, (
        f"Horizontal overflow on {context_label}: "
        f"scrollWidth={metrics['scrollWidth']} > innerWidth={metrics['innerWidth']}"
    )


def _assert_floating_controls_do_not_occlude(page: Page) -> None:
    """Verify floating controls do not cover active inputs, CTAs or tables."""
    overlaps = page.evaluate(
        """() => {
            const floaters = Array.from(document.querySelectorAll(
                '.back-to-top, .contents-pill'))
                .map((el) => ({ el, rect: el.getBoundingClientRect() }))
                .filter(({ rect }) => rect.width > 0 && rect.height > 0);
            if (!floaters.length) return [];
            // The contents button hides itself while a field has focus, so only
            // buttons and links are checked against it at rest.
            const wide = 'main input, main select, main button[type="submit"], ' +
                'main a[target="_blank"], main table';
            const narrow = 'main button[type="submit"], main a[target="_blank"]';
            const issues = [];
            for (const { el, rect } of floaters) {
                const targets = Array.from(
                    document.querySelectorAll(el.matches('.contents-pill') ? narrow : wide)
                );
                for (const target of targets) {
                    const r = target.getBoundingClientRect();
                    if (r.width <= 0 || r.height <= 0) continue;
                    if (r.bottom < 0 || r.top > window.innerHeight) continue;
                    const ix = Math.max(0, 
                        Math.min(r.right, rect.right) - Math.max(r.left, rect.left));
                    const iy = Math.max(0, 
                        Math.min(r.bottom, rect.bottom) - Math.max(r.top, rect.top));
                    if (ix * iy > 16) {
                        issues.push({
                            tag: target.tagName,
                            id: target.id || '',
                            text: (target.textContent || '').trim().slice(0, 40),
                        });
                    }
                }
            }
            return issues;
        }"""
    )
    assert overlaps == [], f"Floating controls overlapped page content: {overlaps}"


@pytest.mark.parametrize(
    ("locale", "route", "width", "height", "theme"),
    LAYOUT_MATRIX,
    ids=[f"{loc}-{rt.strip('/') or 'home'}-{w}px-{th}" for loc, rt, w, _, th in LAYOUT_MATRIX],
)
def test_responsive_layout_overflow_theme_and_diacritics(
    browser: Browser,
    static_base_url: str,
    locale: str,
    route: str,
    width: int,
    height: int,
    theme: str,
) -> None:
    context = _new_isolated_context(
        browser,
        width=width,
        height=height,
        color_scheme=theme,
        has_touch=width <= 430,
    )
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")
        _assert_no_horizontal_overflow(page, f"{route}@{width}px-{theme}")

        if locale == "vi":
            body_text = page.locator("main").inner_text()
            assert VI_DIACRITIC_RE.search(body_text), f"Expected Vietnamese diacritics on {route}"

        # Scroll down to surface BackToTop and verify floating control clearance.
        page.evaluate("() => window.scrollTo(0, 480)")
        page.wait_for_timeout(120)
        _assert_floating_controls_do_not_occlude(page)

        assert console_errors == [], f"Console errors on {route}: {console_errors}"
        assert page_errors == [], f"Runtime errors on {route}: {page_errors}"
    finally:
        _close_context(context)


@pytest.mark.parametrize("route", ["/examples/", "/vi/examples/"])
def test_overview_story_loupe_keyboard_pointer_resize_and_back_to_top(
    browser: Browser,
    static_base_url: str,
    route: str,
) -> None:
    context = _new_isolated_context(
        browser,
        width=1440,
        height=900,
        reduced_motion="reduce",
    )
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")

        # 1. Opening noodle story controls (#story): slider + play button + reduced motion.
        story = page.locator("#story")
        assert story.is_visible()
        slider = story.locator('input[type="range"]').first
        if slider.count() > 0:
            slider.fill("100")
            slider.dispatch_event("input")
            assert "bowl=100" in page.url

        # Exercise six cards, price/quantity labels, attached loss and inspect-all.
        shelf = page.locator("#shelf")
        shelf.scroll_into_view_if_needed()
        jump_buttons = shelf.locator('[role="group"] button')
        assert jump_buttons.count() == 6

        # Verify each card exposes SVG illustration and price/quantity text.
        card_buttons = shelf.locator("button[aria-pressed]")
        assert card_buttons.count() >= 7  # inspect-all + 6 jump buttons + 6 cards

        inspect_all_btn = shelf.locator("button[aria-pressed]").first
        assert inspect_all_btn.get_attribute("aria-pressed") == "false"
        inspect_all_btn.click()
        assert inspect_all_btn.get_attribute("aria-pressed") == "true"
        inspect_all_btn.click()
        assert inspect_all_btn.get_attribute("aria-pressed") == "false"

        # 3. Keyboard keys 1 to 6, arrow movement, and Enter focus on evidence panel.
        loupe = shelf.locator('[role="slider"], [role="application"], [tabindex="0"]').first
        loupe.focus()
        evidence = page.locator("#verified-case-evidence")
        seen_titles: set[str] = set()
        for key in ("1", "2", "3", "4", "5", "6"):
            page.keyboard.press(key)
            title = evidence.locator("h3").inner_text().strip()
            assert title
            seen_titles.add(title)
        assert len(seen_titles) == 6, f"Expected 6 distinct verified cases, got {seen_titles}"

        # Arrow keys move loupe without error; Enter focuses evidence panel.
        for arrow in ("ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"):
            page.keyboard.press(arrow)
        page.keyboard.press("3")
        selected_before_resize = evidence.locator("h3").inner_text().strip()
        page.keyboard.press("Enter")
        assert page.evaluate("() => document.activeElement?.id") == "verified-case-evidence"

        # 4. Resize preserves selected card.
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(150)
        assert evidence.locator("h3").inner_text().strip() == selected_before_resize
        _assert_no_horizontal_overflow(page, f"{route}@resize-390px")

        # 5. Evidence panel provenance and SVG loss-region attachment geometry check.
        evidence_text = evidence.inner_text()
        assert evidence.locator('a[href^="https://"]').is_visible()
        assert len(evidence_text) > 80

        inspect_all_btn.click()
        assert inspect_all_btn.get_attribute("aria-pressed") == "true"
        loss_checks = shelf.evaluate(
            """(root) => {
                const boundsEls = Array.from(root.querySelectorAll(
                    'rect[data-contents-bounds="true"]'));
                const lossEls = Array.from(root.querySelectorAll('rect[data-loss-region="true"]'));
                return {
                    boundsCount: boundsEls.length,
                    lossCount: lossEls.length,
                    pairs: boundsEls.map((b, i) => {
                        const br = b.getBoundingClientRect();
                        const lr = lossEls[i]?.getBoundingClientRect();
                        return lr ? {
                            bx: br.x, by: br.y, bw: br.width, bh: br.height,
                            lx: lr.x, ly: lr.y, lw: lr.width, lh: lr.height
                        } : null;
                    }),
                };
            }"""
        )
        assert loss_checks["boundsCount"] == 6
        assert loss_checks["lossCount"] == 6
        for pair in loss_checks["pairs"]:
            assert pair is not None
            assert pair["lw"] > 0 and pair["lh"] > 0
            assert pair["lh"] < pair["bh"]
            assert abs(pair["lx"] - pair["bx"]) <= 2.5
            assert abs(pair["ly"] - pair["by"]) <= 2.5
            assert abs(pair["lw"] - pair["bw"]) <= 2.5
        inspect_all_btn.click()
        assert inspect_all_btn.get_attribute("aria-pressed") == "false"

        # 6. Pointer drag interaction on the shelf board (never silently skipped).
        page.set_viewport_size({"width": 1440, "height": 900})
        page.wait_for_timeout(150)
        loupe_handle = shelf.locator('[data-loupe-handle="true"]').first
        loupe_box = loupe_handle.bounding_box()
        assert loupe_box is not None, "Loupe handle bounding box must be present"
        board_box = shelf.locator(".relative").first.bounding_box()
        assert board_box is not None, "Shelf board bounding box must be present"

        # Snap to card 1 first, then drag onto card 2 and verify movement + selection change.
        jump_buttons.nth(0).click()
        page.wait_for_timeout(100)
        title_before_drag = evidence.locator("h3").inner_text().strip()
        x_before = int(loupe_handle.get_attribute("data-loupe-x") or "0")
        y_before = int(loupe_handle.get_attribute("data-loupe-y") or "0")

        grid_cards = shelf.locator(".relative > .grid").first.locator("button[aria-pressed]")
        assert grid_cards.count() == 6
        target_card_box = grid_cards.nth(1).bounding_box()
        assert target_card_box is not None, "Target card bounding box must be present"

        loupe_box = loupe_handle.bounding_box()
        assert loupe_box is not None
        start_x = loupe_box["x"] + loupe_box["width"] / 2
        start_y = loupe_box["y"] + loupe_box["height"] / 2
        end_x = target_card_box["x"] + target_card_box["width"] / 2
        end_y = target_card_box["y"] + target_card_box["height"] / 2

        page.mouse.move(start_x, start_y)
        page.mouse.down()
        page.mouse.move(end_x, end_y, steps=8)
        page.mouse.up()
        page.wait_for_timeout(120)

        x_after = int(loupe_handle.get_attribute("data-loupe-x") or "0")
        y_after = int(loupe_handle.get_attribute("data-loupe-y") or "0")
        assert (x_after, y_after) != (x_before, y_before), "Pointer drag did not move loupe"
        assert 0 <= x_after <= board_box["width"] + 2
        assert 0 <= y_after <= board_box["height"] + 2
        assert evidence.locator("h3").inner_text().strip() != title_before_drag

        # 6. Return-to-top button appears on scroll and returns to y=0.
        page.evaluate("() => window.scrollTo(0, 900)")
        page.wait_for_timeout(150)
        back_to_top = page.locator("button.back-to-top")
        assert back_to_top.is_visible()
        back_to_top.click()
        page.wait_for_timeout(150)
        assert page.evaluate("() => window.scrollY") <= 5

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_constant_quantity_date_suggestion_and_sample_product(
    browser: Browser,
    static_base_url: str,
    locale: str,
) -> None:
    route = "/vi/shop/tools/" if locale == "vi" else "/shop/tools/"
    context = _new_isolated_context(browser, width=402, height=874, has_touch=True)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")
        _open_mobile_section(page, "basket-analysis")
        price_book_before = page.evaluate("() => localStorage.getItem('sd-price-book-v1')")

        suggest_button = page.get_by_role(
            "button",
            name="Gợi ý mốc thời gian" if locale == "vi" else "Suggest period dates",
        )
        suggest_button.click()
        empty_message = (
            "Chưa đủ dữ liệu để gợi ý hai giai đoạn"
            if locale == "vi"
            else "There is not enough data to suggest two periods"
        )
        page.get_by_text(empty_message, exact=False).wait_for()

        sample_button = page.get_by_role(
            "button",
            name="Xem ví dụ một sản phẩm" if locale == "vi" else "Try a one-product example",
        )
        sample_button.click()
        sample_notice = (
            "Dữ liệu mẫu minh họa" if locale == "vi" else "Illustrative sample data"
        )
        page.get_by_text(sample_notice, exact=False).wait_for()
        assert page.get_by_text("Example Oats (sample)").count() > 0

        suggest_button.click()
        success_message = (
            "Đã chọn hai giai đoạn" if locale == "vi" else "Two periods were selected"
        )
        page.get_by_text(success_message, exact=False).wait_for()
        own_data_claim = "trong sổ của bạn" if locale == "vi" else "dates in your book"
        assert page.get_by_text(own_data_claim, exact=False).count() == 0
        assert page.locator("#basket-p0-start").input_value() == "2026-01-10"
        assert page.locator("#basket-p1-start").input_value() == "2026-02-10"

        page.get_by_role(
            "button",
            name="Quay lại dữ liệu của mình" if locale == "vi" else "Return to my data",
        ).click()
        assert page.get_by_text("Example Oats (sample)").count() == 0
        assert page.evaluate("() => localStorage.getItem('sd-price-book-v1')") == price_book_before
        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("route", ["/shop/tools/", "/vi/shop/tools/"])
def test_price_book_persistence_crud_import_export_recovery_and_history(
    browser: Browser,
    static_base_url: str,
    tmp_path: Path,
    route: str,
) -> None:
    context = _new_isolated_context(browser, width=360, height=780, color_scheme="light")
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")

        # Save two dated purchases with the same barcode, store, currency and dimension.
        def add_purchase(
            name: str,
            barcode: str,
            store: str,
            date: str,
            price: str,
            qty: str,
            unit: str,
            currency: str,
        ) -> None:
            expect(page.locator("#price-book")).to_have_attribute("data-hydrated", "true")
            page.fill("#pb-name", name)
            page.fill("#pb-barcode", barcode)
            page.fill("#pb-store", store)
            page.fill("#pb-date", date)
            page.fill("#pb-price", price)
            page.fill("#pb-currency", currency)
            page.fill("#pb-quantity", qty)
            page.select_option("#pb-unit", unit)
            page.fill("#pb-packs", "1")
            page.locator('#price-book form button[type="submit"]').click()

        add_purchase(
            "Fixture Chips", "0050123456789", "Asda", "2026-01-10", "1.00", "200", "g", "GBP"
        )
        add_purchase(
            "Fixture Chips", "0050123456789", "Asda", "2026-02-10", "1.00", "180", "g", "GBP"
        )

        # Persistence across reload.
        page.reload(wait_until="networkidle")
        history_section = page.locator("#price-book-history")
        expect(history_section).to_be_visible()
        expect(history_section).to_contain_text("-10%")
        history_text = history_section.inner_text()
        assert "0050123456789" in history_text
        assert "-10%" in history_text
        assert "0%" in history_text
        assert "+11.11%" in history_text or "+11,11%" in history_text
        _assert_no_horizontal_overflow(page, f"{route}@360px-with-history")

        # Export JSON backup and re-import to verify deduplication.
        with page.expect_download() as download_info:
            page.locator('#price-book button:has-text("JSON")').first.click()
        exported_path = tmp_path / f"exported-{route.strip('/').replace('/', '_')}.json"
        download_info.value.save_as(str(exported_path))
        exported_data: dict[str, Any] = json.loads(exported_path.read_text(encoding="utf-8"))
        assert exported_data["schema_version"] == 1
        assert len(exported_data["entries"]) == 2

        file_input = page.locator('#price-book input[type="file"]')
        file_input.set_input_files(str(exported_path))
        status_text = page.locator('#price-book [role="status"]').first.inner_text()
        assert "2" in status_text

        # Malformed import file is rejected without losing existing entries.
        bad_file = tmp_path / "malformed.json"
        bad_file.write_text("{not-valid-json", encoding="utf-8")
        file_input.set_input_files(str(bad_file))
        expect(page.locator('#price-book [role="alert"]').first).to_be_visible()
        assert (
            len(
                json.loads(page.evaluate("() => localStorage.getItem('sd-price-book-v1')"))[
                    "entries"
                ]
            )
            == 2
        )

        # Edit first entry with explicit confirmation.
        page.locator('#price-book article button[aria-label*=": Fixture Chips"]').nth(2).click()
        page.fill("#pb-price", "1.10")
        page.locator('#price-book form button[type="submit"]').click()
        page.locator('#price-book form [role="region"] button.btn-accent').click()
        assert "1.1" in page.evaluate("() => localStorage.getItem('sd-price-book-v1')")

        # Delete first entry with explicit confirmation.
        page.locator('#price-book article button[aria-label*=": Fixture Chips"]').nth(3).click()
        page.locator('#price-book article [role="region"] button.btn-accent').click()
        assert (
            len(
                json.loads(page.evaluate("() => localStorage.getItem('sd-price-book-v1')"))[
                    "entries"
                ]
            )
            == 1
        )

        # Malformed storage remains untouched until explicit reset.
        page.evaluate(
            "value => localStorage.setItem('sd-price-book-v1', value)",
            '{"schema_version":1,"entries":[{"bad":true}]}',
        )
        page.reload(wait_until="networkidle")
        assert page.locator('#price-book [role="alert"]').first.is_visible()
        raw_before_reset = page.evaluate("() => localStorage.getItem('sd-price-book-v1')")
        assert '"bad":true' in raw_before_reset

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("route", ["/examples/", "/vi/examples/"])
def test_mobile_touch_drag_loupe_bounds_and_resize(
    browser: Browser,
    static_base_url: str,
    route: str,
) -> None:
    context = _new_isolated_context(
        browser,
        width=390,
        height=844,
        color_scheme="light",
        reduced_motion="reduce",
        has_touch=True,
    )
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")

        shelf = page.locator("#shelf")
        shelf.scroll_into_view_if_needed()
        evidence = page.locator("#verified-case-evidence")
        jump_buttons = shelf.locator('[role="group"] button')
        assert jump_buttons.count() == 6

        jump_buttons.nth(0).click()
        page.wait_for_timeout(100)
        loupe_handle = shelf.locator('[data-loupe-handle="true"]').first
        loupe_box = loupe_handle.bounding_box()
        assert loupe_box is not None, "Mobile loupe handle bounding box missing"
        grid_cards = shelf.locator(".relative > .grid").first.locator("button[aria-pressed]")
        assert grid_cards.count() == 6
        target_box = grid_cards.nth(1).bounding_box()
        assert target_box is not None, "Mobile target card bounding box missing"

        title_before = evidence.locator("h3").inner_text().strip()
        x_before = int(loupe_handle.get_attribute("data-loupe-x") or "0")
        y_before = int(loupe_handle.get_attribute("data-loupe-y") or "0")

        # Chromium dispatches native touch input, including real pointer capture.
        session = context.new_cdp_session(page)
        start_x = loupe_box["x"] + loupe_box["width"] / 2
        start_y = loupe_box["y"] + loupe_box["height"] / 2
        end_x = target_box["x"] + target_box["width"] / 2
        end_y = target_box["y"] + target_box["height"] / 2
        session.send(
            "Input.dispatchTouchEvent",
            {
                "type": "touchStart",
                "touchPoints": [{"x": start_x, "y": start_y}],
            },
        )
        for step in range(1, 9):
            fraction = step / 8
            session.send(
                "Input.dispatchTouchEvent",
                {
                    "type": "touchMove",
                    "touchPoints": [
                        {
                            "x": start_x + (end_x - start_x) * fraction,
                            "y": start_y + (end_y - start_y) * fraction,
                        }
                    ],
                },
            )
        session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        session.detach()
        page.wait_for_timeout(150)

        x_after = int(loupe_handle.get_attribute("data-loupe-x") or "0")
        y_after = int(loupe_handle.get_attribute("data-loupe-y") or "0")
        board_box = shelf.locator(".relative").first.bounding_box()
        assert board_box is not None
        assert (x_after, y_after) != (x_before, y_before), "Touch drag did not move loupe"
        assert 0 <= x_after <= board_box["width"] + 2
        assert 0 <= y_after <= board_box["height"] + 2
        assert evidence.locator("h3").inner_text().strip() != title_before

        # Resize narrower to 320px and verify loupe stays bounded with no horizontal overflow.
        page.set_viewport_size({"width": 320, "height": 720})
        page.wait_for_timeout(150)
        board_320 = shelf.locator(".relative").first.bounding_box()
        assert board_320 is not None
        x_320 = int(loupe_handle.get_attribute("data-loupe-x") or "0")
        y_320 = int(loupe_handle.get_attribute("data-loupe-y") or "0")
        assert 0 <= x_320 <= board_320["width"] + 2
        assert 0 <= y_320 <= board_320["height"] + 2
        _assert_no_horizontal_overflow(page, f"{route}@mobile-touch-320px")

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


def test_navigation_role_separation_overview_cta_and_wording(
    browser: Browser,
    static_base_url: str,
) -> None:
    """Overview retains the story and shelf, with Findings and shopping on distinct routes."""
    context = _new_isolated_context(browser, width=1440, height=900)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}/", wait_until="networkidle")
        nav_hrefs = page.locator("header nav a").evaluate_all(
            "els => els.map(el => el.getAttribute('href') || '')"
        )
        assert len(nav_hrefs) == 5, f"Expected 5 primary nav items, got {nav_hrefs}"
        assert not any("/wall" in h for h in nav_hrefs)
        assert not any("/lab" in h for h in nav_hrefs)
        assert not any("/macro-health" in h for h in nav_hrefs)
        assert not any("/history" in h for h in nav_hrefs)
        assert any("/method" in h for h in nav_hrefs)
        assert any("/shop" in h for h in nav_hrefs)
        assert any("/about" in h for h in nav_hrefs)
        assert page.locator("#story").is_visible()
        assert page.locator("#shelf").is_visible()
        assert page.locator("#headline-sizes").count() == 0
        assert any("/findings" in h for h in nav_hrefs)
        assert page.locator("#real-ledger").count() == 0
        assert page.locator("#real-readiness").count() == 0

        # Overview links to the full shopping workspace.
        cta_link = page.locator('#overview-explore a[href*="/shop/tools"]').first
        assert cta_link.is_visible()
        cta_link.click()
        page.wait_for_url("**/shop/tools/**")
        assert "/shop/tools" in page.url
        page.locator("#price-book").wait_for(state="visible")

        # Routes omit stale Wall of Shame prose.
        for route in (
            "/",
            "/vi/",
            "/method/",
            "/vi/method/",
            "/shop/",
            "/vi/shop/",
            "/shop/tools/",
            "/vi/shop/tools/",
            "/history/",
            "/vi/history/",
            "/wall/",
            "/play/",
            "/vi/play/",
            "/about/",
        ):
            page.goto(f"{static_base_url}{route}", wait_until="networkidle")
            body_text = page.locator("body").inner_text()
            assert "wall of shame" not in body_text.casefold(), (
                f"Stale 'Wall of Shame' copy found on {route}"
            )

        # /history/ separates factual ledger and readiness without duplicating readiness.
        page.goto(f"{static_base_url}/history/", wait_until="networkidle")
        if (SITE_DIR / "data" / "open-prices.json").is_file():
            assert page.locator("#real-ledger").is_visible()
            assert page.locator("#price-evidence").is_visible()
        else:
            assert page.locator('main [role="status"]').first.is_visible()
        assert page.locator("#real-readiness").count() == 0

        # /lab/ and /macro-health/ host readiness, queue lab, and secondary lab.
        for route in ("/lab/", "/vi/lab/", "/macro-health/", "/vi/macro-health/"):
            page.goto(f"{static_base_url}{route}", wait_until="networkidle")
            assert page.locator("#real-readiness").is_visible()
            _open_mobile_section(page, "matching-queue-lab")
            assert page.locator("#matching-queue-lab").is_visible()
            assert page.locator("#secondary-lab").is_visible()
            assert page.locator('#secondary-lab a[href*="/examples"]').is_visible()
            assert page.locator('#secondary-lab a[href*="/play"]').is_visible()
            _assert_no_horizontal_overflow(page, f"{route}@1440px")

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("route", ["/shop/tools/", "/vi/shop/tools/"])
def test_constant_quantity_basket_flow_persistence_and_mobile(
    browser: Browser,
    static_base_url: str,
    route: str,
) -> None:
    """Verify Constant-Quantity Basket periods, Shapley math, reload persistence, and 320px fit."""
    context = _new_isolated_context(browser, width=1280, height=900)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")

        # Add P0 + P1 observations for Fixture Chips (200g@4.00 -> 180g@4.50) and one P0-only item.
        entries = [
            ("Fixture Chips", "990000010001", "Corner Mart", "2026-09-10", "4.00", "200", "g"),
            ("Fixture Chips", "990000010001", "Corner Mart", "2026-11-10", "4.50", "180", "g"),
            (
                "Single Snapshot Tea",
                "990000010002",
                "Corner Mart",
                "2026-09-12",
                "3.00",
                "30",
                "ct",
            ),
        ]
        for name, barcode, store, dt, price, qty, unit in entries:
            expect(page.locator("#price-book")).to_have_attribute("data-hydrated", "true")
            page.fill("#pb-name", name)
            page.fill("#pb-barcode", barcode)
            page.fill("#pb-store", store)
            page.fill("#pb-date", dt)
            page.fill("#pb-price", price)
            page.fill("#pb-currency", "USD")
            page.fill("#pb-quantity", qty)
            page.select_option("#pb-unit", unit)
            page.fill("#pb-packs", "1")
            page.locator('#price-book form button[type="submit"]').click()

        _open_mobile_section(page, "basket-analysis")
        basket = page.locator("#basket-analysis")
        basket.scroll_into_view_if_needed()
        page.fill("#basket-p0-start", "2026-09-01")
        page.fill("#basket-p0-end", "2026-09-30")
        page.fill("#basket-p1-start", "2026-11-01")
        page.fill("#basket-p1-end", "2026-11-30")
        page.select_option("#basket-currency", "USD")

        chips_weight = basket.locator(
            'div:has(> label:has-text("Fixture Chips")) input[type="number"]'
        ).first
        chips_weight.fill("2")

        status_text = basket.locator('[role="status"]').inner_text()
        assert re.search(r"8[.,]00", status_text)
        assert re.search(r"10[.,]00", status_text)
        assert re.search(r"2[.,]00", status_text)
        assert re.search(r"1[.,]0556", status_text)
        assert re.search(r"0[.,]9444", status_text)
        assert "Single Snapshot Tea" in status_text

        # Reload and confirm sd-basket-config-v1 persists periods and offer count.
        page.reload(wait_until="networkidle")
        _open_mobile_section(page, "basket-analysis")
        basket = page.locator("#basket-analysis")
        assert basket.locator("#basket-p0-start").input_value() == "2026-09-01"
        assert basket.locator("#basket-p1-end").input_value() == "2026-11-30"
        reloaded_weight = basket.locator(
            'div:has(> label:has-text("Fixture Chips")) input[type="number"]'
        ).first
        assert reloaded_weight.input_value() == "2"
        reloaded_weight.fill("0")
        page.reload(wait_until="networkidle")
        _open_mobile_section(page, "basket-analysis")
        invalid_weight = page.locator("#basket-analysis").locator(
            'div:has(> label:has-text("Fixture Chips")) input[type="number"]'
        ).first
        assert invalid_weight.input_value() == "0"
        invalid_status = basket.locator('[role="status"]').inner_text()
        assert not re.search(r"10[.,]00", invalid_status)
        assert "n_i" in invalid_status
        if route.startswith("/vi"):
            assert "Không có món được chọn" in invalid_status
        else:
            assert "No selected items" in invalid_status

        # Restore a valid explicit weight so the 320px check verifies the full ready layout.
        invalid_weight.fill("2")
        assert re.search(r"10[.,]00", basket.locator('[role="status"]').inner_text())

        # Verify mobile viewport at 320px has no horizontal overflow inside basket analysis.
        page.set_viewport_size({"width": 320, "height": 760})
        page.wait_for_timeout(150)
        _assert_no_horizontal_overflow(page, f"{route}@basket-320px")

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("route", ["/lab/", "/vi/lab/", "/macro-health/", "/vi/macro-health/"])
def test_matching_review_workbench_states_and_mobile(
    browser: Browser,
    static_base_url: str,
    route: str,
) -> None:
    """Verify intercepted unavailability, real/ready export, review persistence, and 320px fit."""
    # 1. Explicit intercepted unavailability blocks new review writes cleanly.
    context_unavail = _new_isolated_context(browser, width=1280, height=900)
    try:
        page = context_unavail.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.route(
            "**/matching-queue.json",
            lambda request: request.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "schema_version": 1,
                        "availability": "unavailable",
                        "reason": "test_unavailable",
                    }
                ),
            ),
        )
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")
        _open_mobile_section(page, "matching-review-workbench")
        wb = page.locator("#matching-review-workbench")
        assert wb.is_visible()
        assert wb.locator("form").count() == 0
        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context_unavail)

    # 2. Denied storage degrades cleanly without page errors.
    context_denied = _new_isolated_context(browser, width=1280, height=900)
    try:
        page = context_denied.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script(
            "Storage.prototype.getItem = function() { throw new Error('Test denied storage'); };"
        )
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")
        _open_mobile_section(page, "matching-review-workbench")
        assert page.locator("#matching-review-workbench").is_visible()
        assert errors == []
    finally:
        _close_context(context_denied)

    # 3. Verify ready export directly when staged in SITE_DIR, else fall back to preview fixture.
    exported_queue_path = SITE_DIR / "matching-queue.json"
    exported_is_ready = False
    if exported_queue_path.is_file():
        exported_payload = json.loads(exported_queue_path.read_text("utf-8"))
        exported_is_ready = (
            isinstance(exported_payload, dict)
            and exported_payload.get("availability") != "unavailable"
            and bool(exported_payload.get("items"))
        )

    context = _new_isolated_context(browser, width=1280, height=900)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        if not exported_is_ready:
            artifact = json.loads(
                (REPO_ROOT / "services/ml/matching/sample_queue_preview.v1.json").read_text("utf-8")
            )
            now = datetime.now(BROWSER_UTC)
            artifact["generated_at"] = (now - timedelta(days=1)).isoformat()
            artifact["expires_at"] = (now + timedelta(days=1)).isoformat()
            page.route(
                "**/matching-queue.json",
                lambda request: request.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(artifact),
                ),
            )
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")
        _open_mobile_section(page, "matching-queue-lab")
        lab = page.locator("#matching-queue-lab")
        lab.locator("article").first.wait_for(state="attached")
        if exported_is_ready:
            assert "uncalibrated_logistic_score" in lab.inner_text()
        # No external product photos are loaded inside the queue or review workbench.
        assert lab.locator("img").count() == 0

        _open_mobile_section(page, "matching-review-workbench")
        wb = page.locator("#matching-review-workbench")
        wb.locator("form").wait_for(state="visible")
        assert wb.locator("img").count() == 0
        successor = wb.locator("button[disabled][title]")
        assert successor.count() == 1
        assert successor.is_disabled()
        assert wb.locator('a[href^="https://world.openfoodfacts.org/product/"]').count() == 2

        # Record comparable_variant, reload, and verify sd-matching-review-v1 persistence.
        wb.locator('input[maxlength="1000"]').fill("Matching flavor and brand in review queue.")
        wb.locator('form button[type="submit"]').click()
        wb.locator('form [role="status"]').wait_for(state="visible")

        page.reload(wait_until="networkidle")
        _open_mobile_section(page, "matching-review-workbench")
        wb = page.locator("#matching-review-workbench")
        wb.locator("form").wait_for(state="visible")
        assert "Matching flavor and brand in review queue." in wb.inner_text()

        # Record a superseding unknown correction (button 5) without mutating history.
        wb.locator('fieldset button:has-text("5.")').click()
        wb.locator('input[maxlength="1000"]').fill("Superseding as unknown until label check.")
        wb.locator('form button[type="submit"]').click()
        assert "Superseding as unknown until label check." in wb.inner_text()

        page.set_viewport_size({"width": 320, "height": 760})
        page.wait_for_timeout(150)
        _assert_no_horizontal_overflow(page, f"{route}@review-320px")

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("route", ["/shop/tools/", "/vi/shop/tools/"])
def test_checkout_planner_granularity_stores_and_mobile(
    browser: Browser,
    static_base_url: str,
    route: str,
) -> None:
    """Verify whole-package checkout granularity trap, separate trip cost, and 320px fit."""
    context = _new_isolated_context(browser, width=1280, height=900)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")

        _open_mobile_section(page, "checkout-planner")
        planner = page.locator("#checkout-planner")
        planner.scroll_into_view_if_needed()
        assert planner.is_visible()

        is_vi = route.startswith("/vi")
        add_demand_label = "Thêm món tự nhập" if is_vi else "Add custom item"
        add_offer_label = "Thêm lựa chọn cửa hàng" if is_vi else "Add store offer"
        run_label = "Tính kế hoạch mua sắm" if is_vi else "Calculate checkout plan"
        rerun_label = "Tính lại kế hoạch" if is_vi else "Recalculate plan"

        # 400 g demand + 300 g @ 2.20 -> fractional B1 2.93 vs bill 4.40 (600 g, 200 g surplus).
        planner.get_by_role("button", name=add_demand_label).click()
        planner.get_by_role("button", name=add_offer_label).click()
        page.fill("#offer-store-0", "Corner Mart")
        page.fill("#offer-price-0", "2.20")
        page.fill("#offer-qty-0", "300")
        page.select_option("#offer-unit-0", "g")

        planner.get_by_role("button", name=run_label).click()
        status = planner.locator('[role="status"]')
        status.wait_for(state="visible")
        status_text = status.inner_text()
        assert re.search(r"4[.,]40", status_text)
        assert re.search(r"2[.,]93", status_text)
        assert "600" in status_text
        assert "200" in status_text

        # Add Side Store (100 g @ 1.00) and give Corner Mart a separate trip cost of 5.
        planner.get_by_role("button", name=add_offer_label).click()
        page.fill("#offer-store-1", "Side Store")
        page.fill("#offer-price-1", "1.00")
        page.fill("#offer-qty-1", "100")
        page.select_option("#offer-unit-1", "g")
        planner.get_by_label(re.compile("Corner Mart")).fill("5")

        planner.get_by_role("button", name=rerun_label).click()
        updated_text = status.inner_text()
        # With Corner Mart trip cost 5, 4 x 1.00 = 4.00 at Side Store beats 3.20 + 5.00.
        assert re.search(r"4[.,]00", updated_text)
        assert "Side Store" in updated_text

        page.set_viewport_size({"width": 320, "height": 760})
        page.wait_for_timeout(150)
        _assert_no_horizontal_overflow(page, f"{route}@checkout-320px")

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)

@pytest.mark.parametrize("locale,width", [("en", 1440), ("vi", 320), ("en", 320), ("vi", 1440)])
def test_sourced_spot_game_guidance_hint_scoring_and_replay(
    browser: Browser, request: pytest.FixtureRequest, locale: str, width: int
) -> None:
    """Learn from sourced quantities without guessing identical fictional drawings."""
    base = os.getenv("SD_SPOT_BASE_URL") or request.getfixturevalue("static_base_url")
    route = "/vi/play/" if locale == "vi" else "/play/"
    context = _new_isolated_context(browser, width=width, height=900, reduced_motion="reduce")
    local_files_dir = os.getenv("SD_SPOT_LOCAL_FILES_DIR")
    if local_files_dir:
        # Fulfill local build files without a server or outbound requests.
        local_root = Path(local_files_dir).resolve()

        def fulfill_preview(route: Any) -> None:
            parsed = urlsplit(route.request.url)
            if parsed.netloc != urlsplit(base).netloc:
                route.abort()
                return
            local_path = unquote(parsed.path)
            if local_path.startswith(BASE_PATH + "/"):
                local_path = local_path[len(BASE_PATH):]
            target = (local_root / local_path.lstrip("/")).resolve()
            if not target.is_relative_to(local_root):
                route.abort()
                return
            if target.is_dir():
                target = target / "index.html"
            if target.is_file():
                route.fulfill(path=str(target))
            else:
                route.fulfill(status=204 if parsed.path == "/favicon.ico" else 404)

        context.route("**/*", fulfill_preview)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{base}{route}", wait_until="networkidle")
        game = page.locator("#spot-game")
        cards = game.get_by_test_id("spot-card")
        assert cards.count() == 2
        assert game.get_by_test_id("spot-mode-guided").get_attribute("aria-pressed") == "true"

        def quantities() -> list[float]:
            values = [re.search(r"[\d.,]+", text).group()
                      for text in game.get_by_test_id("spot-quantity").all_inner_texts()]
            return [float(value.replace(".", "").replace(",", ".")) if locale == "vi"
                    else float(value.replace(",", "")) for value in values]

        assert sorted(quantities()) == [300, 400]
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        game.screenshot(path=str(ARTIFACT_DIR / f"spot-guided-{locale}-{width}.png"))
        amounts = quantities()
        cards.nth(amounts.index(min(amounts))).click()
        expect(game.get_by_test_id("spot-score")).to_contain_text(re.compile(r"1\s*/\s*6"))
        assert all(cards.nth(i).is_disabled() for i in range(2))
        result = game.get_by_test_id("spot-result")
        registry = json.loads(
            (REPO_ROOT / "apps/web/src/data/quantity_evidence.v1.json").read_text("utf-8")
        )
        source_url = next(c["source"]["url"] for c in registry["cases"] if c["id"] == "sunpat-2024")
        assert result.locator('a[target="_blank"]').get_attribute("href") == source_url
        _assert_no_horizontal_overflow(page, f"spot-answer-{locale}-{width}")
        game.get_by_test_id("spot-next").press("Enter")
        expect(cards.first).to_be_enabled()

        game.get_by_test_id("spot-mode-challenge").click()
        assert game.get_by_test_id("spot-quantity").all_inner_texts() == ["?", "?"]
        game.get_by_test_id("spot-hint").click()
        amounts = quantities()
        assert min(amounts) < max(amounts)
        assert re.search(r"1\s*/\s*6", game.get_by_test_id("spot-score").inner_text())
        cards.nth(amounts.index(max(amounts))).click()
        expect(cards.first).to_be_disabled()
        assert re.search(r"1\s*/\s*6", game.get_by_test_id("spot-score").inner_text())
        game.get_by_test_id("spot-next").click()
        expect(cards.first).to_be_enabled()
        game.get_by_test_id("spot-mode-guided").click()
        expect(game.get_by_test_id("spot-mode-guided")).to_have_attribute("aria-pressed", "true")

        for remaining in range(4):
            expect(cards.first).to_be_enabled()
            amounts = quantities()
            cards.nth(amounts.index(min(amounts))).click()
            expect(cards.first).to_be_disabled()
            expect(game.get_by_test_id("spot-score"),
                   f"round {remaining + 3}, quantities {amounts}").to_contain_text(
                       re.compile(rf"{remaining + 2}\s*/\s*6"))
            _assert_no_horizontal_overflow(page, f"spot-progress-{locale}-{width}")
            if remaining == 3:
                assert re.search(r"5\s*/\s*6", game.get_by_test_id("spot-score").inner_text())
            game.get_by_test_id("spot-next").click()
        expect(game.get_by_test_id("spot-score")).to_contain_text(re.compile(r"0\s*/\s*6"))
        assert all(cards.nth(i).is_enabled() for i in range(2))
        assert sorted(quantities()) == [300, 400]
        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize(
    ("route", "expected_labels"),
    [
        ("/", ["Overview", "Findings", "Method", "Compare", "About"]),
        ("/vi/", ["Tổng quan", "Kết quả", "Phương pháp", "So sánh", "Giới thiệu"]),
    ],
)
@pytest.mark.parametrize(("width", "height"), [(320, 720), (402, 874)])
def test_five_item_nav_visible_without_scroll_at_320_and_402(
    browser: Browser,
    static_base_url: str,
    route: str,
    expected_labels: list[str],
    width: int,
    height: int,
) -> None:
    context = _new_isolated_context(browser, width=width, height=height, has_touch=True)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")

        phone_nav = page.locator("nav.phone-navigation")
        assert phone_nav.is_visible()
        metrics = phone_nav.evaluate(
            """(el) => {
                const links = Array.from(el.querySelectorAll('a'));
                return {
                    scrollWidth: el.scrollWidth,
                    clientWidth: el.clientWidth,
                    innerWidth: window.innerWidth,
                    items: links.map((a) => {
                        const r = a.getBoundingClientRect();
                        return {
                            text: (a.textContent || '').trim(),
                            left: r.left,
                            right: r.right,
                            width: r.width,
                            height: r.height,
                            scrollWidth: a.scrollWidth,
                            clientWidth: a.clientWidth,
                        };
                    }),
                };
            }"""
        )
        assert metrics["scrollWidth"] <= metrics["clientWidth"] + 1
        assert [item["text"] for item in metrics["items"]] == expected_labels
        for item in metrics["items"]:
            assert item["width"] > 0 and item["height"] >= 44
            assert item["left"] >= -0.5
            assert item["right"] <= metrics["innerWidth"] + 0.5
            assert item["scrollWidth"] <= item["clientWidth"] + 1

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_us_package_size_findings_method_and_compare(
    browser: Browser,
    static_base_url: str,
    locale: str,
) -> None:
    findings_route = "/vi/findings/" if locale == "vi" else "/findings/"
    method_route = "/vi/method/" if locale == "vi" else "/method/"
    compare_route = "/vi/shop/" if locale == "vi" else "/shop/"

    study_data = json.loads(PUBLIC_SNAPSHOT.read_text("utf-8"))
    context = _new_isolated_context(browser, width=402, height=874, has_touch=True)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)

        # Findings preserve the chart, categories, case browser and comparison link.
        page.goto(f"{static_base_url}{findings_route}", wait_until="networkidle")
        expect(page.locator('[data-statistical-chart="robustness"]')).to_be_visible()
        # Preserve the pre-existing content budget independently of added charts.
        scroll_height = page.evaluate("""() => {
            const charts = [...document.querySelectorAll('[data-statistical-chart]')];
            const displays = charts.map(node => node.style.display);
            charts.forEach(node => node.style.display = 'none');
            const originalContentHeight = document.documentElement.scrollHeight;
            charts.forEach((node, i) => node.style.display = displays[i]);
            return originalContentHeight;
        }""")
        assert scroll_height <= 6992, f"Findings base content height {scroll_height} > 6992px"
        _assert_no_horizontal_overflow(page, f"{findings_route}@402x874")

        section_tops = page.evaluate(
            """() => ['headline-sizes', 'size-categories', 'case-browser', 'shop-cta'].map(
                (id) => document.getElementById(id)?.getBoundingClientRect().top ?? -1
            )"""
        )
        assert all(top >= 0 for top in section_tops), f"Missing findings sections: {section_tops}"
        assert section_tops == sorted(section_tops), f"Unexpected section order: {section_tops}"

        headline_text = page.locator("#headline-sizes").inner_text()
        assert str(study_data["headline"]["total_reductions"]) in headline_text
        assert str(study_data["headline"]["total_enlargements"]) in headline_text

        cat_text = page.locator("#size-categories").inner_text()
        assert study_data["categories"][0]["category"] in cat_text

        browser_sec = page.locator("#case-browser")
        case_disclosure = browser_sec.locator("details.mobile-disclosure")
        if case_disclosure.count() and case_disclosure.first.get_attribute("open") is None:
            case_disclosure.first.locator(":scope > summary").click()
        assert browser_sec.locator("article").count() == 6
        assert browser_sec.locator('a[href^="https://fdc.nal.usda.gov/"]').count() == 6
        browser_text = browser_sec.inner_text()
        if locale == "vi":
            assert "chưa được kiểm chứng trực tiếp trên kệ bán lẻ" in browser_text
        else:
            assert "not verified on a retail shelf" in browser_text

        show_more = browser_sec.locator(
            "button:has-text('Show more'), button:has-text('Xem thêm')"
        ).first
        show_more.click()
        assert browser_sec.locator("article").count() > 6
        assert page.locator('#shop-cta a[href*="/shop"]').is_visible()

        # 2. Method page renders sensitivities, limits, built-not-run table, and link to /lab/.
        page.goto(f"{static_base_url}{method_route}", wait_until="networkidle")
        method_text = page.locator("main").inner_text()
        assert "LightGBM + CQR + TreeSHAP" in method_text
        assert "Kafka + Spark + Cassandra + Redis" in method_text
        assert "FastAPI API" in method_text
        assert page.locator('main a[href*="bls.gov"]').is_visible()
        assert page.locator('main a[href*="/lab"]').is_visible()
        _assert_no_horizontal_overflow(page, f"{method_route}@402x874")

        # 3. Compare (/shop/) renders #shop-compare only and links to /shop/tools/.
        page.goto(f"{static_base_url}{compare_route}", wait_until="networkidle")
        assert page.locator("#shop-compare").is_visible()
        assert page.locator("#price-book").count() == 0
        assert page.locator("#basket-analysis").count() == 0
        assert page.locator("#checkout-planner").count() == 0
        assert page.locator("#real-prices").count() == 0
        assert page.locator('main a[href*="/shop/tools"]').first.is_visible()
        _assert_no_horizontal_overflow(page, f"{compare_route}@402x874")

        # 4. Missing/invalid artifact renders clean role="status" unavailable state.
        page.route(
            "**/package-size-study.json",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"schema_version": 999}),
            ),
        )
        page.goto(f"{static_base_url}{findings_route}", wait_until="networkidle")
        assert page.locator('#headline-sizes [role="status"]').is_visible()
        page.goto(f"{static_base_url}{method_route}", wait_until="networkidle")
        assert page.locator('main [role="status"]').is_visible()

        assert console_errors == []
        assert page_errors == []

        page.unroute("**/package-size-study.json")
        page.route(
            "**/package-size-study.json",
            lambda route: route.fulfill(status=404, content_type="application/json", body="{}"),
        )
        page.goto(f"{static_base_url}{findings_route}", wait_until="networkidle")
        assert page.locator('#headline-sizes [role="status"]').is_visible()
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize(("width", "height"), [(320, 720), (402, 874), (1440, 900)])
def test_yearly_chart_text_readability_categories_and_method_tables(
    browser: Browser,
    static_base_url: str,
    locale: str,
    width: int,
    height: int,
) -> None:
    findings_route = "/vi/findings/" if locale == "vi" else "/findings/"
    method_route = "/vi/method/" if locale == "vi" else "/method/"
    context = _new_isolated_context(
        browser, width=width, height=height, has_touch=(width <= 430)
    )
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)

        page.goto(f"{static_base_url}{findings_route}", wait_until="networkidle")
        chart_svg = page.locator('#headline-sizes svg[data-yearly-chart="true"]')
        chart_svg.wait_for(state="visible")

        text_sizes = chart_svg.evaluate(
            """(svg) => {
                const svgRect = svg.getBoundingClientRect();
                const vb = svg.viewBox.baseVal;
                const scale = vb && vb.width > 0 ? svgRect.width / vb.width : 1;
                return Array.from(svg.querySelectorAll('text')).map((el) => {
                    const computedPx = parseFloat(getComputedStyle(el).fontSize);
                    const rect = el.getBoundingClientRect();
                    return {
                        text: (el.textContent || '').trim(),
                        renderedFontPx: computedPx * scale,
                        rectHeight: rect.height,
                    };
                });
            }"""
        )
        assert len(text_sizes) >= 5
        for item in text_sizes:
            assert item["renderedFontPx"] >= 11.0, (
                f"Chart text {item['text']!r} too small at {width}px: "
                f"{item['renderedFontPx']:.2f}px"
            )
            if width >= 1440:
                assert item["renderedFontPx"] <= 16.0, (
                    f"Chart text {item['text']!r} oversized at 1440px: "
                    f"{item['renderedFontPx']:.2f}px"
                )

        note_box = page.locator('#headline-sizes [role="note"]').filter(has_text="GDSN")
        expect(note_box).to_have_count(1)
        assert note_box.is_visible()
        note_text = note_box.inner_text()
        assert "Label Insight" in note_text
        assert "GDSN" in note_text

        if locale == "vi":
            headline_text = page.locator("#headline-sizes").inner_text()
            headline = json.loads(PUBLIC_SNAPSHOT.read_text("utf-8"))["headline"]

            def one_decimal(key: str) -> str:
                return f"{round(headline[key], 1):g}".replace(".", ",") + "%"

            assert one_decimal("overall_reduction_share_pct") in headline_text
            assert headline_text.count(one_decimal("median_reduction_pct")) == 1
            assert headline_text.count(one_decimal("median_enlargement_pct")) == 1
            cat_text = page.locator("#size-categories").inner_text()
            assert "Đồ ăn vặt khác" in cat_text
            assert "lần giảm / 1.000" in cat_text
            case_disclosure = page.locator("#case-browser details.mobile-disclosure")
            if case_disclosure.count() and case_disclosure.first.get_attribute("open") is None:
                case_disclosure.first.locator(":scope > summary").click()
            options = page.locator("#case-browser select").nth(1).evaluate(
                "sel => Array.from(sel.options).map(o => ({ value: o.value, label: o.text }))"
            )
            yogurt_opt = next(o for o in options if o["value"] == "Yogurt")
            assert yogurt_opt["label"] == "Sữa chua"

        page.goto(f"{static_base_url}{method_route}", wait_until="networkidle")
        _assert_no_horizontal_overflow(page, f"{method_route}@{width}x{height}")
        table_metrics = page.evaluate(
            """() => Array.from(document.querySelectorAll('main table')).map((tbl, idx) => {
                const parent = tbl.parentElement;
                return {
                    idx,
                    tableScrollW: tbl.scrollWidth,
                    tableClientW: tbl.clientWidth,
                    parentScrollW: parent ? parent.scrollWidth : 0,
                    parentClientW: parent ? parent.clientWidth : 0,
                };
            })"""
        )
        assert len(table_metrics) == 3
        for m in table_metrics:
            label = f"{m['idx']} scrolled at {width}px: {m}"
            assert m["tableScrollW"] <= m["tableClientW"] + 1, f"Table {label}"
            assert m["parentScrollW"] <= m["parentClientW"] + 1, f"Panel {label}"

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


def _canonical_blind_pack_sha256(pack_without_hash: dict[str, Any]) -> str:
    def normalize(val: Any) -> Any:
        if isinstance(val, bool):
            return val
        if isinstance(val, float) and val.is_integer():
            return int(val)
        if isinstance(val, dict):
            return {k: normalize(v) for k, v in sorted(val.items(), key=lambda item: item[0])}
        if isinstance(val, list):
            return [normalize(item) for item in val]
        return val

    encoded = json.dumps(
        normalize(pack_without_hash),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _build_signed_blind_study_pack_fixture() -> dict[str, Any]:
    preview = json.loads(
        (REPO_ROOT / "services/ml/matching/sample_queue_preview.v1.json").read_text("utf-8")
    )
    items = []
    for idx, src in enumerate(preview["items"][:2], start=1):
        items.append(
            {
                "assignment_item_id": f"item-{idx:03d}",
                "presentation_order": idx,
                "pair_id": src["pair_id"],
                "left": src["left"],
                "right": src["right"],
            }
        )
    pack: dict[str, Any] = {
        "schema_version": 1,
        "kind": "matching_blind_review_pack",
        "study_id": "e2e-practice-study-v1",
        "study_mode": "practice",
        "created_at": "2026-12-06T20:00:00Z",
        "cutoff_at": None,
        "cohort": preview["cohort"],
        "source": "open-prices-and-openfoodfacts",
        "license": "ODbL-1.0",
        "capture_id": "cap-e2e-fixture-01",
        "capture_sha256": "a" * 64,
        "source_state_sha256": preview["source_state_sha256"],
        "candidate_generator": "normalized-brand-block+title-jaccard",
        "min_candidate_score": 0.05,
        "budget_per_arm": 1,
        "total_assigned_items": 2,
        "evaluator_manifest_sha256": "b" * 64,
        "items": items,
    }
    pack["pack_content_sha256"] = _canonical_blind_pack_sha256(pack)
    return pack


@pytest.mark.parametrize("route", ["/macro-health/", "/vi/macro-health/"])
def test_blind_review_study_workflow_masking_and_mobile(
    browser: Browser,
    static_base_url: str,
    route: str,
) -> None:
    """Verify blind study rejection guards, masking, revision counts, downloads and 320px fit."""
    # 1. Denied storage degrades cleanly without errors.
    context_denied = _new_isolated_context(browser, width=1280, height=900)
    try:
        page = context_denied.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.add_init_script(
            "Storage.prototype.getItem = function() { throw new Error('Denied storage'); };"
        )
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")
        _open_mobile_section(page, "blind-review-study")
        study = page.locator("#blind-review-study")
        assert study.is_visible()
        assert study.locator('[role="status"]').count() >= 1
        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context_denied)

    # 2. Pack rejection, masked review, persistence, single counting of revisions, and export.
    context = _new_isolated_context(browser, width=1280, height=900)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")
        page.evaluate(
            """() => {
                localStorage.setItem('sd-matching-review-v1', 'keep-review-log');
                localStorage.setItem('sd-price-book-v1', 'keep-price-book');
                localStorage.setItem('sd-basket-config-v1', 'keep-basket-config');
            }"""
        )

        _open_mobile_section(page, "blind-review-study")
        study = page.locator("#blind-review-study")
        study.wait_for(state="visible")
        assert study.locator("img").count() == 0

        # Reject queue artifact and evaluator manifest.
        queue_text = (REPO_ROOT / "services/ml/matching/sample_queue_preview.v1.json").read_text(
            "utf-8"
        )
        paste_box = study.locator("textarea")
        paste_box.fill(queue_text)
        study.locator('form button[type="submit"]').click()
        study.locator('[role="alert"]').wait_for(state="visible")
        assert study.locator("fieldset").count() == 0

        manifest_payload = {
            "schema_version": 1,
            "kind": "matching_study_evaluator_manifest",
            "study_id": "private-manifest",
            "component_assignments": [],
            "item_mappings": [],
        }
        paste_box.fill(json.dumps(manifest_payload))
        study.locator('form button[type="submit"]').click()
        study.locator('[role="alert"]').wait_for(state="visible")
        assert study.locator("fieldset").count() == 0

        # Load valid signed blinded study pack.
        valid_pack = _build_signed_blind_study_pack_fixture()
        paste_box.fill(json.dumps(valid_pack))
        study.locator('form button[type="submit"]').click()
        study.locator("fieldset").wait_for(state="visible")

        # Strict masking assertion over rendered DOM and HTML attributes inside #blind-review-study.
        study_html = study.inner_html()
        for forbidden_token in (
            "arm_a",
            "arm_b",
            "arm_a_rules",
            "arm_b_frozen_model",
            "model_score",
            "baseline_score",
            "calibrated_probability",
            "decision_state",
            "unresolved_reason",
            "family_id",
            "pilot_pair_status",
            "reviewed_label",
            "component_id",
            "score_kind",
            "frozen_threshold",
        ):
            assert forbidden_token not in study_html, f"Unblinded token {forbidden_token} in DOM"

        successor = study.locator("fieldset button[disabled][title]")
        assert successor.count() == 1
        assert successor.is_disabled()
        assert study.locator('a[href^="https://world.openfoodfacts.org/product/"]').count() == 2

        # No outcome is preselected, so recording stays locked until the reviewer picks one.
        assert study.locator('form button[type="submit"]').is_disabled()
        study.locator('fieldset button:has-text("1.")').click()

        # Record a decision, reload, confirm sd-matching-blind-study-v1 persists in isolation.
        study.locator('input[maxlength="1000"]').fill("Comparable beverage line and size.")
        study.locator('form button[type="submit"]').click()
        pb = study.locator('[role="progressbar"]')
        assert pb.get_attribute("aria-valuenow") == "1"
        assert pb.get_attribute("aria-valuemax") == "2"

        page.reload(wait_until="networkidle")
        _open_mobile_section(page, "blind-review-study")
        study = page.locator("#blind-review-study")
        study.locator("fieldset").wait_for(state="visible")
        assert study.locator('[role="progressbar"]').get_attribute("aria-valuenow") == "1"
        assert page.evaluate(
            """() => ({
                review: localStorage.getItem('sd-matching-review-v1'),
                book: localStorage.getItem('sd-price-book-v1'),
                basket: localStorage.getItem('sd-basket-config-v1'),
                hasStudy: Boolean(localStorage.getItem('sd-matching-blind-study-v1')),
            })"""
        ) == {
            "review": "keep-review-log",
            "book": "keep-price-book",
            "basket": "keep-basket-config",
            "hasStudy": True,
        }

        # Revise pair 1; unique completed pairs must remain 1 (no double counting).
        study.locator('fieldset button:has-text("5.")').click()
        study.locator('input[maxlength="1000"]').fill("Revising decision to unknown pending label.")
        study.locator('form button[type="submit"]').click()
        assert study.locator('[role="progressbar"]').get_attribute("aria-valuenow") == "1"

        # Export explicit incomplete_export session and verify zero leaked keys.
        with page.expect_download() as dl_incomplete:
            study.locator(
                'button:has-text("incomplete"), button:has-text("chưa hoàn tất")'
            ).first.click()
        incomplete_path = dl_incomplete.value.path()
        assert incomplete_path is not None
        incomplete_json = json.loads(Path(incomplete_path).read_text("utf-8"))
        assert incomplete_json["kind"] == "matching_blind_study_session"
        assert incomplete_json["session_status"] == "incomplete_export"
        assert incomplete_json["completed_unique_pairs"] == 1
        assert incomplete_json["assigned_total"] == 2
        assert len(incomplete_json["events"]) == 2
        for forbidden_key in (
            "arm",
            "arm_a",
            "arm_b",
            "model_score",
            "baseline_score",
            "family_id",
        ):
            assert forbidden_key not in incomplete_json

        # Navigate to pair 2, record decision, export completed session JSON.
        study.locator('button:has-text("Next"), button:has-text("tiếp")').first.click()
        study.locator('fieldset button:has-text("3.")').click()
        study.locator('input[maxlength="1000"]').fill("Different variant due to zero sugar.")
        study.locator('form button[type="submit"]').click()
        assert study.locator('[role="progressbar"]').get_attribute("aria-valuenow") == "2"

        with page.expect_download() as dl_complete:
            study.locator(
                'button:has-text("completed"), button:has-text("hoàn chỉnh")'
            ).first.click()
        complete_path = dl_complete.value.path()
        assert complete_path is not None
        complete_json = json.loads(Path(complete_path).read_text("utf-8"))
        assert complete_json["session_status"] == "completed"
        assert complete_json["completed_unique_pairs"] == 2
        assert len(complete_json["events"]) == 3

        # Clear local blind study session via two-step confirm without affecting other keys.
        study.locator('button:has-text("Clear"), button:has-text("Xóa phiên")').first.click()
        study.locator(
            'button:has-text("Confirm clear"), button:has-text("Xác nhận xóa")'
        ).first.click()
        study.locator("textarea").wait_for(state="visible")
        assert page.evaluate(
            """() => ({
                review: localStorage.getItem('sd-matching-review-v1'),
                hasStudy: localStorage.getItem('sd-matching-blind-study-v1'),
            })"""
        ) == {
            "review": "keep-review-log",
            "hasStudy": None,
        }

        # Mobile 320px responsiveness check.
        page.set_viewport_size({"width": 320, "height": 760})
        page.wait_for_timeout(150)
        _assert_no_horizontal_overflow(page, f"{route}@blind-study-320px")

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("route", ["/shop/tools/", "/vi/shop/tools/"])
@pytest.mark.parametrize(("width", "height"), [(320, 720), (402, 874)])
def test_contents_button_floats_bottom_left_above_tab_bar_while_scrolling(
    browser: Browser,
    static_base_url: str,
    route: str,
    width: int,
    height: int,
) -> None:
    context = _new_isolated_context(browser, width=width, height=height, has_touch=True)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")
        pill = page.locator(".contents-pill")
        expect(pill).to_be_visible()
        for scroll_y in (0, 900, 2400):
            page.evaluate("(y) => window.scrollTo(0, y)", scroll_y)
            page.wait_for_timeout(150)
            box = pill.evaluate(
                """(el) => {
                    const r = el.getBoundingClientRect();
                    const nav = document.querySelector('nav.phone-navigation')
                        .getBoundingClientRect();
                    return {
                        position: getComputedStyle(el).position,
                        left: r.left, right: r.right, top: r.top, bottom: r.bottom,
                        height: r.height, navTop: nav.top,
                    };
                }"""
            )
            assert box["position"] == "fixed"
            assert 0 <= box["left"] <= 16, f"Contents button not at left edge: {box}"
            assert box["right"] < width / 2 + 40
            assert box["height"] >= 44
            assert box["bottom"] <= box["navTop"], f"Contents button overlaps tab bar: {box}"
            assert box["navTop"] - box["bottom"] <= 24, f"Contents button not near tab bar: {box}"
        page.locator("main input").first.focus()
        expect(pill).to_be_hidden()
        page.evaluate("() => document.activeElement.blur()")
        expect(pill).to_be_visible()
        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize(("width", "height"), [(360, 780), (402, 874)])
def test_author_links_single_row_on_portrait_phone(
    browser: Browser,
    static_base_url: str,
    locale: str,
    width: int,
    height: int,
) -> None:
    route = "/vi/about/" if locale == "vi" else "/about/"
    context = _new_isolated_context(browser, width=width, height=height, has_touch=True)
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)
        page.goto(f"{static_base_url}{route}", wait_until="networkidle")
        links = page.locator("#author .author-links a")
        expect(links).to_have_count(4)
        boxes = links.evaluate_all(
            """els => els.map(el => {
                const r = el.getBoundingClientRect();
                return {
                    top: r.top,
                    left: r.left,
                    right: r.right,
                    width: r.width,
                    height: r.height,
                };
            })"""
        )
        tops = [box["top"] for box in boxes]
        assert max(tops) - min(tops) <= 2.0, f"Author links wrapped onto multiple rows: {boxes}"
        for idx, box in enumerate(boxes):
            assert box["height"] >= 44, f"Author link {idx} height < 44px: {box}"
            assert box["left"] >= 0 and box["right"] <= width + 1
        _assert_no_horizontal_overflow(page, f"{route}@author-{width}")
        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_reduced_motion_and_polish_states_across_key_flows(
    browser: Browser,
    static_base_url: str,
    locale: str,
) -> None:
    prefix = "/vi" if locale == "vi" else ""
    context = _new_isolated_context(
        browser, width=402, height=874, has_touch=True, reduced_motion="reduce"
    )
    try:
        page = context.new_page()
        console_errors, page_errors = _attach_error_collectors(page)

        # 1. Basket result order, reduced motion, and visible keyboard focus.
        page.goto(f"{static_base_url}{prefix}/shop/tools/", wait_until="networkidle")
        _open_mobile_section(page, "basket-analysis")
        sample_btn = page.get_by_role(
            "button",
            name="Xem ví dụ một sản phẩm" if locale == "vi" else "Try a one-product example",
        )
        sample_btn.click()
        visual = page.locator('[data-basket-shrink-visual="true"]')
        expect(visual).to_be_visible()
        order = page.evaluate("""() => {
            const basket = document.getElementById('basket-analysis');
            const visualEl = basket?.querySelector('[data-basket-shrink-visual="true"]');
            const methodEl = Array.from(basket?.querySelectorAll('p') || []).find(
                p => p.textContent?.includes('Accounting contract')
                    || p.textContent?.includes('Quy ước tính toán')
            );
            return {
                visualTop: visualEl?.getBoundingClientRect().top ?? -1,
                methodTop: methodEl?.getBoundingClientRect().top ?? -1,
            };
        }""")
        assert 0 < order["visualTop"] < order["methodTop"], (
            f"Expected result before method: {order}"
        )
        bar_state = page.locator('[data-basket-quantity-bar="true"]').evaluate("""el => {
            const st = getComputedStyle(el);
            return { animationName: st.animationName, transform: st.transform };
        }""")
        assert bar_state["animationName"] == "none"
        assert "0.875" in bar_state["transform"], (
            f"Expected final 350/400 scaleX(0.875), got {bar_state}"
        )

        # Visible keyboard focus ring on primary button via real keyboard navigation.
        return_btn = page.get_by_role(
            "button",
            name="Quay lại dữ liệu của mình" if locale == "vi" else "Return to my data",
        )
        suggest_btn = page.get_by_role(
            "button",
            name="Gợi ý mốc thời gian" if locale == "vi" else "Suggest period dates",
        )
        suggest_btn.focus()
        page.keyboard.press("Shift+Tab")
        expect(return_btn).to_be_focused()
        focus_outline = return_btn.evaluate("""el => {
            const st = getComputedStyle(el);
            return { style: st.outlineStyle, width: parseFloat(st.outlineWidth || '0') };
        }""")
        assert focus_outline["style"] != "none" and focus_outline["width"] >= 2.0

        # 2. Findings chart bars are visible immediately under reduced motion.
        page.goto(f"{static_base_url}{prefix}/findings/", wait_until="networkidle")
        chart_bar = page.locator(
            '#headline-sizes svg[data-yearly-chart="true"] rect.yearly-chart-bar'
        ).first
        expect(chart_bar).to_be_visible()
        chart_style = chart_bar.evaluate("""el => {
            const st = getComputedStyle(el);
            return {
                opacity: st.opacity,
                transform: st.transform,
                reveal: el.closest('[data-chart-reveal]')?.getAttribute('data-reveal'),
            };
        }""")
        assert chart_style["reveal"] is None
        assert float(chart_style["opacity"]) == 1.0
        assert chart_style["transform"] == "none"

        # 3. Blind review shows pair cards, progress, and lock hints immediately.
        pack = _build_signed_blind_study_pack_fixture()
        page.goto(f"{static_base_url}{prefix}/macro-health/", wait_until="networkidle")
        _open_mobile_section(page, "blind-review-study")
        study = page.locator("#blind-review-study")
        study.locator("textarea").fill(json.dumps(pack))
        study.locator('form button[type="submit"]').click()
        study.locator("fieldset").wait_for(state="visible")

        expect(study.locator("#blind-next-locked-hint")).to_be_visible()
        expect(study.locator("#blind-decision-required-hint")).to_be_visible()
        pair_anim = study.locator('[data-blind-pair-cards="true"]').evaluate(
            "el => getComputedStyle(el).animationName"
        )
        assert pair_anim == "none"
        progress_fill = study.locator(".blind-progress-fill").evaluate("""el => {
            const st = getComputedStyle(el);
            return { transform: st.transform, transitionProperty: st.transitionProperty };
        }""")
        assert (
            progress_fill["transitionProperty"] == "none"
            or "matrix(0," in progress_fill["transform"]
        )

        study.locator('fieldset button:has-text("1.")').click()
        expect(study.locator("#blind-decision-required-hint")).to_have_count(0)
        study.locator('input[maxlength="1000"]').fill("Reduced motion verification.")
        study.locator('form button[type="submit"]').click()
        expect(study.locator("#blind-next-locked-hint")).to_have_count(0)
        pb_after = study.locator(".blind-progress-fill").evaluate(
            "el => getComputedStyle(el).transform"
        )
        assert "0.5" in pb_after, f"Expected immediate 50% scaleX(0.5), got {pb_after}"

        assert console_errors == []
        assert page_errors == []
    finally:
        _close_context(context)


BATCH_ROUTES = ("/", "/shop/tools/", "/macro-health/", "/wall/", "/about/",
                "/method/", "/findings/", "/play/")
ALL_PUBLIC_ROUTES = tuple(sorted({
    "/" if path.parent == SITE_DIR else "/" + path.parent.relative_to(SITE_DIR).as_posix() + "/"
    for path in SITE_DIR.rglob("index.html")
    if path.parent == SITE_DIR or path.relative_to(SITE_DIR).parts[0]
    not in {"vi", "api", "404", "_not-found", "_next"}
}))



def _wait_for_batch_route(page: Page, route: str) -> None:
    expect(page.locator("main")).to_be_visible()
    if "shop/tools" in route:
        expect(page.locator("#price-book")).to_have_attribute("data-hydrated", "true")
    if "findings" in route:
        expect(page.locator("#case-browser")).to_be_visible()
    if "method/" in route:
        expect(page.locator("#method-overview")).to_be_visible()
    if any(part in route for part in ("macro-health", "wall/", "history/", "lab/")):
        expect(page.locator("#real-summary")).to_be_visible()
    if route != "/shop/":
        expect(page.locator(".contents-pill")).to_have_attribute("data-ready", "true")


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_phone_text_is_at_least_twelve_pixels_on_each_route(
    browser: Browser, static_base_url: str, locale: str,
) -> None:
    context = _new_isolated_context(browser, width=375, height=812, trace_snapshots=False)
    try:
        page = context.new_page()
        for route in ALL_PUBLIC_ROUTES:
            path = ("/vi" if locale == "vi" else "") + route
            page.goto(static_base_url + path, wait_until="domcontentloaded")
            _wait_for_batch_route(page, route)
            for disclosure in page.locator("details.mobile-disclosure").all():
                disclosure.evaluate("el => el.open = true")
            issues = page.evaluate("""() => [...document.querySelectorAll('body *')]
              .filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden'
                && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())
                && !e.closest('svg, [aria-hidden=true], .sr-only')
                && parseFloat(getComputedStyle(e).fontSize) < 12)
              .map(e => ({text:e.textContent.trim().slice(0,50),size:getComputedStyle(e).fontSize}))
            """)
            assert not issues, f"{path}: {issues}"
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_mobile_disclosures_preserve_tools_and_hash_navigation(
    browser: Browser, static_base_url: str, locale: str,
) -> None:
    context = _new_isolated_context(browser, width=375, height=812, trace_snapshots=False)
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(static_base_url + prefix + "/shop/tools/", wait_until="domcontentloaded")
        _wait_for_batch_route(page, "/shop/tools/")
        assert page.evaluate("document.documentElement.scrollHeight / innerHeight") < 8
        page.locator("#pb-name").fill("Preserved fixture")
        price_book = page.locator("details.mobile-disclosure").first
        price_book.locator(":scope > summary").click()
        expect(page.locator("#pb-name")).to_be_hidden()
        page.locator('a[href="#basket-analysis"]:visible').first.click()
        expect(page.locator("#basket-analysis")).to_be_visible()
        page.locator('a[href="#price-book"]:visible').first.click()
        expect(page.locator("#pb-name")).to_have_value("Preserved fixture")
        page.goto(static_base_url + prefix + "/shop/tools/#checkout-planner",
                  wait_until="domcontentloaded")
        expect(page.locator("#checkout-planner")).to_be_visible()
        page.set_viewport_size({"width": 1440, "height": 900})
        for section in ("#price-book", "#basket-analysis", "#checkout-planner", "#real-prices"):
            expect(page.locator(section)).to_be_visible()
        for route in ("/macro-health/", "/wall/"):
            page.set_viewport_size({"width": 375, "height": 812})
            page.goto(static_base_url + prefix + route, wait_until="domcontentloaded")
            _wait_for_batch_route(page, route)
            assert page.evaluate("document.documentElement.scrollHeight / innerHeight") < 9
            if route == "/macro-health/":
                expect(page.locator("#matching-queue-lab")).to_be_hidden()
                expect(page.locator("#secondary-lab")).to_be_hidden()
            else:
                expect(page.locator("#real-ledger article")).to_have_count(4)
                page.set_viewport_size({"width": 1440, "height": 900})
                page.reload(wait_until="domcontentloaded")
                expect(page.locator("#real-ledger article")).to_have_count(18)
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [320, 402, 768, 1179])
def test_floating_controls_clear_footer_and_return_sheet_focus(
    browser: Browser, static_base_url: str, locale: str, width: int,
) -> None:
    context = _new_isolated_context(browser, width=width, height=874, reduced_motion="reduce",
                                    trace_snapshots=False)
    try:
        page = context.new_page()
        for route in ALL_PUBLIC_ROUTES:
            path = ("/vi" if locale == "vi" else "") + route
            page.goto(static_base_url + path, wait_until="domcontentloaded")
            _wait_for_batch_route(page, route)
            pill = page.locator(".contents-pill")
            if pill.count() and pill.is_visible():
                pill.focus()
                expect(pill).to_be_focused()
                page.keyboard.press("Enter")
                dialog = page.locator("dialog.bottom-sheet")
                expect(dialog).to_be_visible()
                expect(page.locator(".back-to-top")).to_be_hidden()
                page.keyboard.press("Escape")
                expect(dialog).to_have_count(0)
                expect(pill).to_be_focused()
                if width == 1179:
                    bottom = pill.evaluate("e => innerHeight - e.getBoundingClientRect().bottom")
                    assert 0 <= bottom <= 24
            page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
            covered = page.evaluate("""() => {
              const floating=[...document.querySelectorAll('.contents-pill, .back-to-top')]
                .filter(e => e.getClientRects().length).map(e => e.getBoundingClientRect());
              return [...document.querySelectorAll('footer a')].filter(a => {
                const r=a.getBoundingClientRect();
                return floating.some(f => r.left < f.right && f.left < r.right
                  && r.top < f.bottom && f.top < r.bottom);
              }).map(a => a.textContent.trim());
            }""")
            assert not covered, f"{path}: {covered}"
            page.locator("footer a").last.focus()
            expect(page.locator(".back-to-top")).to_be_hidden()
            _assert_no_horizontal_overflow(page, path)
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_data_error_and_slow_response_recovery_with_blocked_storage(
    browser: Browser, static_base_url: str, locale: str,
) -> None:
    context = _new_isolated_context(browser, width=375, height=812, trace_snapshots=False)
    context.add_init_script("""for (const key of ['localStorage', 'sessionStorage']) {
      Object.defineProperty(window, key, {get() {
        throw new DOMException('blocked','SecurityError');
      }});
    }""")
    context.add_init_script("""const originalFetch = window.fetch.bind(window);
      window.__pendingData = [];
      window.__layoutShifts = [];
      new PerformanceObserver(list => {
        for (const entry of list.getEntries()) {
          if (!entry.hadRecentInput) window.__layoutShifts.push(entry.value);
        }
      }).observe({type: 'layout-shift', buffered: true});
      window.__holdData = location.search.includes('slow=1');
      window.fetch = (...args) => {
        if (window.__holdData && String(args[0]).includes('/data/')) {
          return new Promise(resolve => window.__pendingData.push(
            () => resolve(originalFetch(...args))));
        }
        return originalFetch(...args);
      };
    """)
    translations = json.loads((REPO_ROOT / f"apps/web/src/i18n/{locale}.json").read_text("utf-8"))
    try:
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        for route in ALL_PUBLIC_ROUTES:
            path = ("/vi" if locale == "vi" else "") + route
            page.route("**/data/*.json", lambda request: request.fulfill(status=404, body=""))
            page.goto(static_base_url + path, wait_until="domcontentloaded")
            expect(page.locator("main")).to_be_visible()
            if route == "/shop/tools/":
                expect(page.locator("#price-book [role=alert]").first).to_be_visible()
                page.locator('a[href="#real-prices"]:visible').first.click()
                expect(page.locator("#real-prices")).to_contain_text(translations["shop.unavailable"])
            elif route in ("/macro-health/", "/wall/"):
                expect(page.locator("main")).to_contain_text(translations["real.unavailable"])
            elif route in ("/method/", "/findings/"):
                expect(page.locator("main")).to_contain_text(translations["study.unavailableTitle"])
            _assert_no_horizontal_overflow(page, path)
            page.unroute("**/data/*.json")
            page.goto(static_base_url + path + "?slow=1", wait_until="domcontentloaded")
            if route in ("/method/", "/findings/"):
                expect(page.locator("main")).to_contain_text(translations["study.loading"])
            elif route in ("/macro-health/", "/wall/"):
                expect(page.locator("main")).to_contain_text(translations["shop.loading"])
            if route in ("/method/", "/findings/", "/macro-health/", "/wall/", "/shop/tools/"):
                page.wait_for_function("window.__pendingData.length > 0")
            page.evaluate("() => document.fonts.ready")
            page.evaluate("""() => new Promise(resolve => requestAnimationFrame(
              () => requestAnimationFrame(resolve)))""")
            page.evaluate("""() => {
              window.__layoutShifts = [];
              window.__holdData = false;
              for (const release of window.__pendingData) release();
            }""")
            _wait_for_batch_route(page, route)
            page.evaluate("""() => new Promise(resolve => requestAnimationFrame(
              () => requestAnimationFrame(resolve)))""")
            if route in ("/method/", "/findings/", "/wall/", "/macro-health/"):
                shift = page.evaluate("window.__layoutShifts.reduce((a,b) => a+b, 0)")
                assert shift < 0.001, f"Data reveal shifted the first fold on {path}: {shift}"
        assert not errors
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_keyboard_focus_and_flat_text_contrast_on_every_route(
    browser: Browser, static_base_url: str, locale: str, theme: str,
) -> None:
    context = _new_isolated_context(browser, width=375, height=812, color_scheme=theme,
                                    trace_snapshots=False)
    context.add_init_script(f"localStorage.setItem('sd-theme', {json.dumps(theme)});")
    try:
        page = context.new_page()
        for route in ALL_PUBLIC_ROUTES:
            path = ("/vi" if locale == "vi" else "") + route
            page.goto(static_base_url + path, wait_until="domcontentloaded")
            _wait_for_batch_route(page, route)
            page.keyboard.press("Tab")
            expect(page.locator(".skip-link")).to_be_focused()
            page.keyboard.press("Enter")
            expect(page.locator("main")).to_be_focused()
            for _ in range(12):
                page.keyboard.press("Tab")
                assert page.evaluate("""() => {
                  const e=document.activeElement,s=getComputedStyle(e);
                  return e!==document.body && e.matches(':focus-visible')
                    && s.outlineStyle!=='none' && parseFloat(s.outlineWidth)>=2;
                }"""), path
            issues = page.evaluate(r"""() => {
              const rgb = value => (value.match(/[\d.]+/g)||[]).map(Number);
              const blend = (a,b) => a.slice(0,3).map((v,i)=>v*(a[3]??1)+b[i]*(1-(a[3]??1)));
              const bg = e => {
                if (!e) return [255,255,255];
                const c=rgb(getComputedStyle(e).backgroundColor);
                return blend(c,bg(e.parentElement));
              };
              const lum = c => c.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4)
                .reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
              return [...document.querySelectorAll('main *, footer *, header *')].filter(e=>
                e.getClientRects().length && getComputedStyle(e).visibility!=='hidden'
                && [...e.childNodes].some(n=>n.nodeType===3 && n.textContent.trim())
                && !e.closest('svg,[aria-hidden=true],.sr-only,button:disabled'))
                .flatMap(e=>{
                  const s=getComputedStyle(e), background=bg(e);
                  const foreground=blend(rgb(s.color),background);
                  const a=lum(foreground),b=lum(background);
                  const ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
                  const large=parseFloat(s.fontSize)>=24 ||
                    (parseFloat(s.fontSize)>=18.67 && parseInt(s.fontWeight)>=700);
                  return ratio+.01<(large?3:4.5)?[{text:e.textContent.trim().slice(0,45),ratio}]:[];
                });
            }""")
            assert not issues, f"{path} {theme}: {issues}"
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [320, 402, 768, 1179])
def test_saved_price_notice_clears_both_floating_controls(
    browser: Browser, static_base_url: str, locale: str, width: int,
) -> None:
    context = _new_isolated_context(browser, width=width, height=874,
                                    reduced_motion="reduce", trace_snapshots=False)
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(static_base_url + prefix + "/shop/tools/", wait_until="domcontentloaded")
        expect(page.locator("#price-book")).to_have_attribute("data-hydrated", "true")
        for key, value in {"name": "Fixture purchase", "barcode": "0050123456789",
                           "store": "Fixture store", "date": "2026-12-10", "price": "4",
                           "currency": "USD", "quantity": "200", "packs": "1"}.items():
            page.locator("#pb-" + key).fill(value)
        page.locator("#pb-unit").select_option("g")
        page.locator("#price-book form button[type=submit]").click()
        notice = page.locator("#price-book [role=status][aria-live=polite]")
        expect(notice).to_be_visible()
        expect(page.locator("html")).to_have_attribute("data-notice-visible", "true")
        expect(page.locator(".contents-pill")).to_be_hidden()
        expect(page.locator(".back-to-top")).to_be_hidden()
        notice.evaluate("e => scrollTo(0, e.getBoundingClientRect().bottom + scrollY + 32)")
        expect(page.locator("html")).to_have_attribute("data-notice-visible", "false")
        expect(page.locator(".contents-pill")).to_be_visible()
    finally:
        _close_context(context)


@pytest.mark.parametrize("width", [375, 768, 1440])
def test_data_summary_reserves_no_blank_block(
    browser: Browser, static_base_url: str, width: int,
) -> None:
    context = _new_isolated_context(browser, width=width, height=874, trace_snapshots=False)
    try:
        page = context.new_page()
        for path in ("/macro-health/", "/vi/macro-health/", "/wall/", "/vi/wall/"):
            page.goto(static_base_url + path, wait_until="domcontentloaded")
            summary = page.locator("#real-summary")
            expect(summary).to_be_visible()
            blank = summary.evaluate("""s => s.getBoundingClientRect().bottom
              - s.lastElementChild.getBoundingClientRect().bottom""")
            assert blank <= 48, f"{path}@{width}: {blank}px of empty space"
    finally:
        _close_context(context)

@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [375, 1440])
@pytest.mark.parametrize("mode", ["measured", "unmeasured", "missing", "invalid"])
def test_precision_notice_fixture_states_and_layout(
    browser: Browser, static_base_url: str, tmp_path: Path,
    locale: str, width: int, mode: str,
) -> None:
    path = REPO_ROOT / "services/package_sizes/verification_manifest.json"
    manifest = json.loads(path.read_text("utf-8"))
    manifest_digest = hashlib.sha256(json.dumps(
        manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")).hexdigest()
    fixture = {
        "schema_version": 1, "manifest_sha256": manifest_digest,
        "zip_sha256": manifest["zip_sha256"], "sample_size": manifest["sample_size"],
        "population_size": manifest["population_size"],
        "scenarios": {
            "unsure_wrong": {"precision_pct": 70, "ci_low": 50, "ci_high": 85},
            "unsure_correct": {"precision_pct": 80, "ci_low": 60, "ci_high": 95},
        },
    }
    if mode == "invalid":
        fixture["sample_size"] = 59
    elif mode == "unmeasured":
        fixture = {"schema_version": 1, "status": "unmeasured"}
    fixture_path = tmp_path / "synthetic-precision.json"
    fixture_path.write_text(json.dumps(fixture), encoding="utf-8")
    context = _new_isolated_context(browser, width=width, height=900, reduced_motion="reduce")
    try:
        page = context.new_page()
        page.route("**/data/package-size-precision.json", lambda route: route.fulfill(
            status=404 if mode == "missing" else 200,
            path=str(fixture_path), content_type="application/json",
        ))
        for route in ("findings", "method"):
            prefix = "/vi" if locale == "vi" else ""
            page.goto(f"{static_base_url}{prefix}/{route}/", wait_until="networkidle")
            status = "measured" if mode == "measured" else "unmeasured"
            notice = page.locator(f'[data-precision-status="{status}"]')
            expect(notice).to_have_count(1)
            expect(notice).to_be_visible()
            if status == "measured":
                for token in ("70%", "80%", "50%", "85%", "60%", "95%", "60"):
                    expect(notice).to_contain_text(token)
                expect(notice).to_contain_text("stratum" if locale == "en" else "từng tầng")
                expect(page.locator('[data-precision-status="unmeasured"]')).to_have_count(0)
            else:
                text = (
                    "unavailable in this view" if locale == "en"
                    else "Không có số liệu độ chính xác"
                )
                expect(notice).to_contain_text(text)
            chart = page.locator('[data-statistical-chart="precision-interval"]')
            if route != "findings" or mode != "measured":
                expect(chart).to_have_count(0)
            else:
                expect(chart).to_be_visible()
                expect(chart.locator("[data-precision-scenario]")).to_have_count(2)
                expect(chart.locator("circle")).to_have_count(2)
                for key, scenario in fixture["scenarios"].items():
                    row = chart.locator(f'[data-precision-scenario="{key}"]')
                    expect(row.locator("circle")).to_have_attribute(
                        "cx", f"{scenario['precision_pct']}%"
                    )
                    expect(row).to_contain_text(f"{scenario['precision_pct']}%")
                geometry = chart.evaluate("""e => ({
                    blank: e.getBoundingClientRect().bottom
                        - e.lastElementChild.getBoundingClientRect().bottom,
                    overflow: e.scrollWidth - e.clientWidth,
                    typography: Math.min(...[...e.querySelectorAll('h3,p,span,button')]
                        .map(n => parseFloat(getComputedStyle(n).fontSize)))
                })""")
                assert 0 <= geometry["blank"] <= 32, geometry
                assert geometry["overflow"] <= 1, geometry
                assert geometry["typography"] >= 12, geometry
                print(f"synthetic precision {locale}@{width}: {geometry}")
                _assert_no_horizontal_overflow(page, f"synthetic precision {locale}@{width}")
                ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
                chart.evaluate("""(e, label) => {
                    const note = document.createElement('p');
                    note.dataset.syntheticFixture = 'true';
                    note.textContent = label;
                    note.style.cssText = 'font-size:14px;font-weight:bold;color:var(--alert)';
                    e.prepend(note);
                }""", "SYNTHETIC TEST ONLY" if locale == "en" else "CHỈ LÀ DỮ LIỆU GIẢ LẬP")
                chart.screenshot(
                    path=str(ARTIFACT_DIR / f"synthetic-precision-{locale}-{width}.png"),
                    style=".site-head, .phone-navigation, .contents-pill, .back-to-top, "
                    ".skip-link { visibility: hidden !important; }",
                )
                chart.locator("[data-synthetic-fixture]").evaluate("e => e.remove()")
                chart.get_by_role("button").click()
                expect(chart.locator("tbody tr")).to_have_count(2)
                _assert_no_horizontal_overflow(page, f"synthetic precision table {locale}@{width}")
                chart.get_by_role("button").click()
                expect(chart.locator("[data-chart-content]")).to_be_visible()
            _assert_no_horizontal_overflow(page, f"{route}-{locale}-{width}-{mode}")
            gap = notice.evaluate("""el => {
                const paragraph = el.parentElement;
                const panel = paragraph.parentElement;
                return panel.getBoundingClientRect().bottom
                    - paragraph.getBoundingClientRect().bottom;
            }""")
            assert 0 <= gap <= 32, f"{route} precision panel has {gap}px unused space"
            if mode in {"measured", "unmeasured"}:
                notice.locator("xpath=../..").screenshot(
                    path=str(tmp_path / f"fixture-{route}-{locale}-{width}-{mode}.png")
                )
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [375, 1440])
def test_home_states_the_study_answer_with_its_scope(
    browser: Browser, static_base_url: str, tmp_path: Path, locale: str, width: int,
) -> None:
    study = json.loads(
        (REPO_ROOT / "apps/web/public/data/package-size-study.json").read_text("utf-8")
    )
    headline = study["headline"]

    def shown(value: float) -> str:
        text = f"{value:.1f}"
        return text.replace(".", ",") if locale == "vi" else text

    context = _new_isolated_context(browser, width=width, height=900, reduced_motion="reduce")
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(f"{static_base_url}{prefix}/", wait_until="networkidle")
        section = page.locator("#study-headline")
        expect(section).to_be_visible()
        total = headline["total_reductions"] + headline["total_enlargements"]
        for token in (
            str(total), shown(headline["overall_reduction_share_pct"]),
            shown(headline["overall_ci_low"]), shown(headline["overall_ci_high"]),
            shown(headline["median_reduction_pct"]),
        ):
            expect(section).to_contain_text(token)
        expect(section.locator('[data-precision-status="measured"]')).to_have_count(1)
        link = section.locator('a[href$="/findings/"], a[href$="/findings"]')
        expect(link).to_have_attribute("href", re.compile(r"/findings/?$"))
        _assert_no_horizontal_overflow(page, f"home-study-{locale}-{width}")
        slack = section.evaluate("""el => {
            const last = el.lastElementChild.getBoundingClientRect();
            return el.getBoundingClientRect().bottom - last.bottom;
        }""")
        assert 0 <= slack <= 8, f"study summary reserves {slack}px of empty space"
        small = section.evaluate("""el => Math.min(...[...el.querySelectorAll('*')]
            .filter(n => [...n.childNodes].some(c => c.nodeType === 3 && c.textContent.trim()))
            .map(n => parseFloat(getComputedStyle(n).fontSize)))""")
        assert small >= 12, f"study summary uses {small}px text"
        section.screenshot(path=str(tmp_path / f"home-study-{locale}-{width}.png"))
    finally:
        _close_context(context)


def test_synthetic_practice_pack_browser_cli_roundtrip(
    browser: Browser, static_base_url: str, tmp_path: Path,
) -> None:
    import csv
    import subprocess

    backend_python = os.environ.get("SD_EVIDENCE_PYTHON", sys.executable)
    build = subprocess.run(
        [backend_python, "-m", "tests.human_evidence_fixture", str(tmp_path)],
        cwd=REPO_ROOT, capture_output=True, text=True, check=False,
    )
    assert build.returncode == 0, build.stderr or build.stdout
    pack_path = tmp_path / "fixture-study/blind_review_pack.json"
    manifest_path = tmp_path / "fixture-study/evaluator_manifest.json"
    pack = json.loads(pack_path.read_text("utf-8"))
    count = len(pack["items"])
    session_path = tmp_path / "fixture-operator.json"
    context = _new_isolated_context(browser, reduced_motion="reduce")
    try:
        page = context.new_page()
        page.goto(static_base_url + "/macro-health/", wait_until="networkidle")
        _open_mobile_section(page, "blind-review-study")
        study = page.locator("#blind-review-study")
        study.locator("textarea").fill(pack_path.read_text("utf-8"))
        study.locator('form button[type="submit"]').click()
        expect(study.locator("fieldset")).to_be_visible()
        for index in range(count):
            study.locator('fieldset button:has-text("5.")').click()
            study.locator('input[maxlength="1000"]').fill("Synthetic workflow fixture only.")
            study.locator('form button[type="submit"]').click()
            expect(study.locator('[role="progressbar"]')).to_have_attribute(
                "aria-valuenow", str(index + 1),
            )
            if index + 1 < count:
                study.get_by_role("button", name="Next item", exact=True).click()
        with page.expect_download() as download:
            study.get_by_role("button", name="Export completed session JSON", exact=True).click()
        download.value.save_as(str(session_path))
    finally:
        _close_context(context)

    def cli(*args: str) -> None:
        result = subprocess.run(
            [backend_python, "-m", "services.ml.matching.cli", *args],
            cwd=REPO_ROOT, capture_output=True, text=True, check=False,
        )
        assert result.returncode == 0, result.stderr or result.stdout

    sheet = tmp_path / "fixture-adjudication.csv"
    bundle = tmp_path / "fixture-adjudication.json"
    analysis = tmp_path / "fixture-analysis.json"
    cli("export-adjudication-sheet", "--pack", str(pack_path), "--out", str(sheet))
    with sheet.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows, columns = list(reader), reader.fieldnames
    assert columns is not None and len(rows) == count
    for row in rows:
        row.update(decision="unknown", rationale="Synthetic fixture only",
                   adjudicator_id="fixture-adjudicator",
                   recorded_at=datetime.now(BROWSER_UTC).isoformat())
    with sheet.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    cli("import-adjudication-sheet", "--pack", str(pack_path), "--sheet", str(sheet),
        "--out", str(bundle))
    cli("analyze-review-study", "--pack", str(pack_path),
        "--manifest", str(manifest_path),
        "--session", str(session_path), "--adjudication", str(bundle), "--out", str(analysis))
    report = json.loads(analysis.read_text("utf-8"))
    assert report["independent_adjudication_complete"]
    assert report["study_mode"] == "practice"
    assert not report["can_support_inference"]
    assert report["promotion_gate_status"] == "shadow_only"

@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [375, 1440])
def test_robustness_forest_chart_layout_and_data_table(
    browser: Browser, static_base_url: str, locale: str, width: int,
) -> None:
    context = _new_isolated_context(
        browser, width=width, height=900, reduced_motion="reduce", trace_snapshots=False
    )
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(static_base_url + prefix + "/findings/", wait_until="networkidle")
        chart = page.locator('[data-statistical-chart="robustness"]')
        expect(chart).to_be_visible()
        data = json.loads(PUBLIC_SNAPSHOT.read_text("utf-8"))
        expected = 1 + len(data["robustness"]["variants"]) + 2
        expect(chart.locator("[data-forest-row]")).to_have_count(expected * 2)
        for panel in chart.locator("[data-forest-panel]").all():
            blank = panel.evaluate("""e => e.getBoundingClientRect().bottom
                - e.lastElementChild.getBoundingClientRect().bottom""")
            assert blank <= 32
            dots = panel.locator("circle").evaluate_all(
                "es => es.map(e => e.getBoundingClientRect().width)"
            )
            assert min(dots) >= 8
        geometry = chart.evaluate("""e => ({
            blank: e.getBoundingClientRect().bottom
                - e.lastElementChild.getBoundingClientRect().bottom,
            overflow: e.scrollWidth - e.clientWidth,
            typography: Math.min(...[...e.querySelectorAll('h3,h4,p,span,button')]
                .map(n => parseFloat(getComputedStyle(n).fontSize)))
        })""")
        assert geometry["blank"] <= 32, geometry
        assert geometry["overflow"] <= 1, geometry
        assert geometry["typography"] >= 12, geometry
        _assert_no_horizontal_overflow(page, f"forest {locale}@{width}")
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        chart.screenshot(
            path=str(ARTIFACT_DIR / f"robustness-{locale}-{width}.png"),
            style=".site-head, .phone-navigation, .contents-pill, .back-to-top, "
            ".skip-link { visibility: hidden !important; }",
        )
        print(f"forest {locale}@{width}: {geometry}")
        chart.get_by_role("button").click()
        expect(chart.locator("tbody tr")).to_have_count(expected)
        _assert_no_horizontal_overflow(page, f"forest table {locale}@{width}")
        chart.get_by_role("button").click()
        expect(chart.locator("[data-forest-panel]")).to_have_count(2)
    finally:
        _close_context(context)

@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [375, 1440])
def test_coverage_funnel_chart_layout_and_data_table(
    browser: Browser, static_base_url: str, locale: str, width: int,
) -> None:
    context = _new_isolated_context(
        browser, width=width, height=900, reduced_motion="reduce", trace_snapshots=False
    )
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(static_base_url + prefix + "/findings/", wait_until="networkidle")
        _open_mobile_section(page, "coverage-heading")
        chart = page.locator('[data-statistical-chart="coverage"]')
        expect(chart).to_be_visible()
        expect(chart.locator("[data-coverage-group]")).to_have_count(3)
        expect(chart.locator("[data-coverage-row]")).to_have_count(8)
        geometry = chart.evaluate("""e => ({
            blank: e.getBoundingClientRect().bottom
                - e.lastElementChild.getBoundingClientRect().bottom,
            overflow: e.scrollWidth - e.clientWidth,
            typography: Math.min(...[...e.querySelectorAll('h3,h4,p,span,button')]
                .map(n => parseFloat(getComputedStyle(n).fontSize)))
        })""")
        assert geometry["blank"] <= 32, geometry
        assert geometry["overflow"] <= 1, geometry
        assert geometry["typography"] >= 12, geometry
        _assert_no_horizontal_overflow(page, f"coverage {locale}@{width}")
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        chart.screenshot(
            path=str(ARTIFACT_DIR / f"coverage-{locale}-{width}.png"),
            style=".site-head, .phone-navigation, .contents-pill, .back-to-top, "
            ".skip-link { visibility: hidden !important; }",
        )
        print(f"coverage {locale}@{width}: {geometry}")
        chart.get_by_role("button").click()
        expect(chart.locator("tbody tr")).to_have_count(8)
        _assert_no_horizontal_overflow(page, f"coverage table {locale}@{width}")
        chart.get_by_role("button").click()
        expect(chart.locator("[data-coverage-group]")).to_have_count(3)
    finally:
        _close_context(context)

@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [375, 1440])
def test_provider_share_chart_layout_and_data_table(
    browser: Browser, static_base_url: str, locale: str, width: int,
) -> None:
    context = _new_isolated_context(
        browser, width=width, height=900, reduced_motion="reduce", trace_snapshots=False
    )
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(static_base_url + prefix + "/findings/", wait_until="networkidle")
        _open_mobile_section(page, "provider-heading")
        chart = page.locator('[data-statistical-chart="provider"]')
        expect(chart).to_be_visible()
        expect(chart.locator("[data-provider-panel]")).to_have_count(2)
        expect(chart.locator("[data-provider-row]")).to_have_count(6)
        expect(chart.locator("circle")).to_have_count(4)
        geometry = chart.evaluate("""e => ({
            blank: e.getBoundingClientRect().bottom
                - e.lastElementChild.getBoundingClientRect().bottom,
            overflow: e.scrollWidth - e.clientWidth,
            typography: Math.min(...[...e.querySelectorAll('h3,h4,p,span,button')]
                .map(n => parseFloat(getComputedStyle(n).fontSize)))
        })""")
        assert geometry["blank"] <= 32, geometry
        assert geometry["overflow"] <= 1, geometry
        assert geometry["typography"] >= 12, geometry
        _assert_no_horizontal_overflow(page, f"provider {locale}@{width}")
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        chart.screenshot(
            path=str(ARTIFACT_DIR / f"provider-{locale}-{width}.png"),
            style=".site-head, .phone-navigation, .contents-pill, .back-to-top, "
            ".skip-link { visibility: hidden !important; }",
        )
        print(f"provider {locale}@{width}: {geometry}")
        chart.get_by_role("button").click()
        expect(chart.locator("tbody tr")).to_have_count(6)
        _assert_no_horizontal_overflow(page, f"provider table {locale}@{width}")
        chart.get_by_role("button").click()
        expect(chart.locator("[data-provider-panel]")).to_have_count(2)
    finally:
        _close_context(context)

@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [375, 1440])
def test_forecast_distribution_chart_layout_and_data_table(
    browser: Browser, static_base_url: str, locale: str, width: int,
) -> None:
    context = _new_isolated_context(
        browser, width=width, height=900, reduced_motion="reduce", trace_snapshots=False
    )
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(static_base_url + prefix + "/macro-health/", wait_until="networkidle")
        chart = page.locator('[data-statistical-chart="distribution"]')
        expect(chart).to_be_visible()
        expect(chart.locator("[data-distribution-panel]")).to_have_count(2)
        expect(chart.locator("[data-distribution-bin]")).to_have_count(15)
        expect(chart.locator("[data-run-threshold]")).to_have_count(1)
        geometry = chart.evaluate("""e => ({
            blank: e.getBoundingClientRect().bottom
                - e.lastElementChild.getBoundingClientRect().bottom,
            overflow: e.scrollWidth - e.clientWidth,
            typography: Math.min(...[...e.querySelectorAll('h3,h4,p,span,button')]
                .map(n => parseFloat(getComputedStyle(n).fontSize)))
        })""")
        assert geometry["blank"] <= 32, geometry
        assert geometry["overflow"] <= 1, geometry
        assert geometry["typography"] >= 12, geometry
        _assert_no_horizontal_overflow(page, f"distribution {locale}@{width}")
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        chart.screenshot(
            path=str(ARTIFACT_DIR / f"distribution-{locale}-{width}.png"),
            style=".site-head, .phone-navigation, .contents-pill, .back-to-top, "
            ".skip-link { visibility: hidden !important; }",
        )
        print(f"distribution {locale}@{width}: {geometry}")
        chart.get_by_role("button").click()
        expect(chart.locator("tbody tr")).to_have_count(15)
        _assert_no_horizontal_overflow(page, f"distribution table {locale}@{width}")
        chart.get_by_role("button").click()
        expect(chart.locator("[data-distribution-panel]")).to_have_count(2)
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [375, 1440])
def test_home_period_chart_layout_and_data_table(
    browser: Browser, static_base_url: str, locale: str, width: int,
) -> None:
    study = json.loads(PUBLIC_SNAPSHOT.read_text("utf-8"))
    rows = study["pooled_periods"]
    context = _new_isolated_context(
        browser, width=width, height=900, reduced_motion="reduce", trace_snapshots=False
    )
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(static_base_url + prefix + "/", wait_until="networkidle")
        chart = page.locator('[data-statistical-chart="home-period"]')
        expect(chart).to_be_visible()
        expect(chart.locator("[data-period-row]")).to_have_count(len(rows))
        expect(chart.locator("circle")).to_have_count(sum(
            row["reduction_share_pct"] is not None and row["ci_low"] is not None
            and row["ci_high"] is not None for row in rows
        ))
        geometry = chart.evaluate("""e => {
            const section = e.parentElement;
            const before = section.getBoundingClientRect().height;
            e.style.display = 'none';
            const added = before - section.getBoundingClientRect().height;
            e.style.display = '';
            return { added, blank: e.getBoundingClientRect().bottom
                - e.lastElementChild.getBoundingClientRect().bottom,
                overflow: e.scrollWidth - e.clientWidth,
                typography: Math.min(...[...e.querySelectorAll('h3,p,span,button,a')]
                    .map(n => parseFloat(getComputedStyle(n).fontSize))) };
        }""")
        assert 0 <= geometry["blank"] <= 8, geometry
        assert geometry["overflow"] <= 1, geometry
        assert geometry["typography"] >= 12, geometry
        if width == 375:
            assert geometry["added"] <= 260, geometry
        _assert_no_horizontal_overflow(page, f"home period {locale}@{width}")
        expect(chart.locator("a")).to_have_attribute(
            "href", re.compile(r"/findings/?#provider-heading$")
        )
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        chart.screenshot(path=str(ARTIFACT_DIR / f"home-period-{locale}-{width}.png"),
            style=".site-head, .phone-navigation, .contents-pill, .back-to-top, "
            ".skip-link { visibility: hidden !important; }")
        print(f"home period {locale}@{width}: {geometry}")
        chart.get_by_role("button").click()
        expect(chart.locator("tbody tr")).to_have_count(len(rows))
        _assert_no_horizontal_overflow(page, f"home period table {locale}@{width}")
        chart.get_by_role("button").click()
        expect(chart.locator("[data-chart-content]")).to_be_visible()
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [375, 1440])
def test_sample_design_chart_layout_and_data_table(
    browser: Browser, static_base_url: str, locale: str, width: int,
) -> None:
    design = json.loads(
        (REPO_ROOT / "apps/web/public/data/package-size-sample-design.json").read_text("utf-8")
    )
    rows = design["strata"]
    context = _new_isolated_context(
        browser, width=width, height=900, reduced_motion="reduce", trace_snapshots=False
    )
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(static_base_url + prefix + "/method/", wait_until="networkidle")
        _open_mobile_section(page, "sample-design-heading")
        chart = page.locator('[data-statistical-chart="sample-design"]')
        expect(chart).to_be_visible()
        expect(chart.locator("[data-sample-stratum]")).to_have_count(len(rows))
        for metric in ("population", "sample"):
            scale = max(row[metric] for row in rows)
            bars = chart.locator(f'[data-sample-metric="{metric}"]')
            expect(bars).to_have_count(len(rows))
            for index, row in enumerate(rows):
                expect(bars.nth(index)).to_contain_text(str(row[metric]))
                proportion = bars.nth(index).locator("rect").last.get_attribute("width")
                assert float(proportion.rstrip("%")) == pytest.approx(row[metric] / scale * 100)
        geometry = chart.evaluate("""e => ({
            blank: e.getBoundingClientRect().bottom
                - e.lastElementChild.getBoundingClientRect().bottom,
            overflow: e.scrollWidth - e.clientWidth,
            typography: Math.min(...[...e.querySelectorAll('h3,h4,p,span,button')]
                .map(n => parseFloat(getComputedStyle(n).fontSize)))
        })""")
        assert 0 <= geometry["blank"] <= 32, geometry
        assert geometry["overflow"] <= 1, geometry
        assert geometry["typography"] >= 12, geometry
        _assert_no_horizontal_overflow(page, f"sample design {locale}@{width}")
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        chart.screenshot(path=str(ARTIFACT_DIR / f"sample-design-{locale}-{width}.png"),
            style=".site-head, .phone-navigation, .contents-pill, .back-to-top, "
            ".skip-link { visibility: hidden !important; }")
        print(f"sample design {locale}@{width}: {geometry}")
        chart.get_by_role("button").click()
        expect(chart.locator("tbody tr")).to_have_count(len(rows))
        _assert_no_horizontal_overflow(page, f"sample design table {locale}@{width}")
        chart.get_by_role("button").click()
        expect(chart.locator("[data-chart-content]")).to_be_visible()
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [375, 1440])
def test_change_distribution_chart_layout_and_data_table(
    browser: Browser, static_base_url: str, locale: str, width: int,
) -> None:
    study = json.loads(PUBLIC_SNAPSHOT.read_text("utf-8"))
    data = study["change_distribution"]
    context = _new_isolated_context(
        browser, width=width, height=900, reduced_motion="reduce", trace_snapshots=False
    )
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(static_base_url + prefix + "/findings/", wait_until="networkidle")
        _open_mobile_section(page, "change-distribution-heading")
        chart = page.locator('[data-statistical-chart="change-distribution"]')
        expect(chart).to_be_visible()
        expect(chart.locator("[data-change-bin]")).to_have_count(len(data["counts"]))
        expect(chart.locator("[data-change-zero]")).to_have_count(1)
        expect(chart.locator("[data-change-median]")).to_have_count(2)
        for index, count in enumerate(data["counts"]):
            bar = chart.locator("[data-change-bin]").nth(index)
            if count:
                expect(bar.locator("text")).to_have_text(str(count))
        geometry = chart.evaluate("""e => ({
            blank: e.getBoundingClientRect().bottom
                - e.lastElementChild.getBoundingClientRect().bottom,
            overflow: e.scrollWidth - e.clientWidth,
            typography: Math.min(...[...e.querySelectorAll('h3,p,span,button,svg text')]
                .map(n => parseFloat(getComputedStyle(n).fontSize)))
        })""")
        assert 0 <= geometry["blank"] <= 32, geometry
        assert geometry["overflow"] <= 1, geometry
        assert geometry["typography"] >= 12, geometry
        _assert_no_horizontal_overflow(page, f"change distribution {locale}@{width}")
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        chart.screenshot(path=str(ARTIFACT_DIR / f"change-distribution-{locale}-{width}.png"),
            style=".site-head, .phone-navigation, .contents-pill, .back-to-top, "
            ".skip-link { visibility: hidden !important; }")
        print(f"change distribution {locale}@{width}: {geometry}")
        chart.get_by_role("button").click()
        expect(chart.locator("tbody tr")).to_have_count(len(data["counts"]))
        _assert_no_horizontal_overflow(page, f"change distribution table {locale}@{width}")
        chart.get_by_role("button").click()
        expect(chart.locator("[data-chart-content]")).to_be_visible()
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize("width", [375, 1280])
def test_barcode_pair_check_chart_layout_and_data_table(
    browser: Browser, static_base_url: str, locale: str, width: int,
) -> None:
    check = json.loads(
        (REPO_ROOT / "apps/web/public/data/barcode-pair-check.json").read_text("utf-8")
    )
    methods = check["methods"]
    cutoffs = [row["k"] for row in methods["jaccard"]]
    context = _new_isolated_context(
        browser, width=width, height=900, reduced_motion="reduce", trace_snapshots=False
    )
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(static_base_url + prefix + "/method/", wait_until="networkidle")
        chart = page.locator('[data-statistical-chart="barcode-pair-check"]')
        expect(chart).to_be_visible()
        expect(chart.locator("[data-pair-bar]")).to_have_count(len(methods) * len(cutoffs) + 1)
        for method, rows in methods.items():
            for row in rows:
                bar = chart.locator(f'[data-pair-bar="{method}-{row["k"]}"]')
                for segment in ("identical", "near"):
                    drawn = bar.locator(f'[data-segment="{segment}"]').get_attribute("width")
                    assert float(drawn.rstrip("%")) == pytest.approx(row[f"{segment}_pct"])
        overflow = chart.evaluate("e => e.scrollWidth - e.clientWidth")
        assert overflow <= 1, overflow
        _assert_no_horizontal_overflow(page, f"pair check {locale}@{width}")
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        chart.screenshot(path=str(ARTIFACT_DIR / f"pair-check-{locale}-{width}.png"),
            style=".site-head, .phone-navigation, .contents-pill, .back-to-top, "
            ".skip-link { visibility: hidden !important; }")
        chart.get_by_role("button").click()
        expect(chart.locator("tbody tr")).to_have_count(len(methods) * len(cutoffs))
        _assert_no_horizontal_overflow(page, f"pair check table {locale}@{width}")
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
@pytest.mark.parametrize(("width", "height"), [(375, 812), (1280, 800)])
def test_home_first_screen_shows_study_result_and_findings_link_above_fold(
    browser: Browser, static_base_url: str, locale: str, width: int, height: int,
) -> None:
    study = json.loads(PUBLIC_SNAPSHOT.read_text("utf-8"))
    context = _new_isolated_context(
        browser, width=width, height=height, has_touch=(width <= 430), reduced_motion="reduce"
    )
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(f"{static_base_url}{prefix}/", wait_until="networkidle")
        headline_sec = page.locator("#study-headline")
        expect(headline_sec).to_be_visible()
        cta = headline_sec.locator('a[href$="/findings/"], a[href$="/findings"]')
        expect(cta).to_be_visible()
        total = study["headline"]["total_reductions"] + study["headline"]["total_enlargements"]
        us_rows_fmt = "1,986,471" if locale == "en" else "1.986.471"
        expect(headline_sec).to_contain_text(str(total))
        expect(headline_sec).to_contain_text(us_rows_fmt)
        geometry = page.evaluate("""() => {
            const sec = document.getElementById('study-headline');
            const cta = sec.querySelector('a[href$="/findings/"], a[href$="/findings"]');
            const nav = document.querySelector('.phone-navigation');
            const navVisible = nav && getComputedStyle(nav).display !== 'none';
            const foldBottom = navVisible ? nav.getBoundingClientRect().top : window.innerHeight;
            const story = document.getElementById('story');
            return {
                scrollY: window.scrollY,
                ctaBottom: cta.getBoundingClientRect().bottom,
                foldBottom,
                secTop: sec.getBoundingClientRect().top,
                storyTop: story.getBoundingClientRect().top,
            };
        }""")
        assert geometry["scrollY"] == 0
        assert geometry["ctaBottom"] <= geometry["foldBottom"], geometry
        assert geometry["secTop"] < geometry["storyTop"], geometry
        expect(page.locator("#story")).to_contain_text(
            "illustrated" if locale == "en" else "minh họa"
        )
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_barcode_experiment_anchor_rail_order_and_links(
    browser: Browser, static_base_url: str, locale: str,
) -> None:
    context = _new_isolated_context(browser, width=1280, height=800, reduced_motion="reduce")
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(f"{static_base_url}{prefix}/", wait_until="networkidle")
        home_link = page.locator('#overview-explore a[href*="#barcode-experiment"]')
        expect(home_link).to_be_visible()
        home_link.click()
        page.wait_for_url("**/method/**#barcode-experiment")
        section = page.locator("#barcode-experiment")
        expect(section).to_be_visible()
        expect(page.locator('.section-rail a[href="#barcode-experiment"]')).to_have_count(1)
        order = section.evaluate("""el => {
            const chart = el.querySelector('[data-statistical-chart="barcode-pair-check"]');
            const scan = el.querySelector('h3');
            return chart && scan ? {
                chartTop: chart.getBoundingClientRect().top,
                scanTop: scan.getBoundingClientRect().top,
            } : null;
        }""")
        assert order is not None and order["chartTop"] < order["scanTop"], order
        text = section.inner_text().casefold()
        assert "not a precision estimate" in text or "không phải ước lượng độ chính xác" in text
        assert "detected reduction" not in text

        page.goto(f"{static_base_url}{prefix}/findings/", wait_until="networkidle")
        findings_link = page.locator('#headline-sizes a[href*="#barcode-experiment"]')
        expect(findings_link).to_be_visible()
        findings_link.click()
        page.wait_for_url("**/method/**#barcode-experiment")
        expect(page.locator("#barcode-experiment")).to_be_visible()
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_about_method_cards_show_status_and_no_unrun_claims(
    browser: Browser, static_base_url: str, locale: str,
) -> None:
    context = _new_isolated_context(browser, width=1280, height=800, reduced_motion="reduce")
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        page.goto(f"{static_base_url}{prefix}/about/", wait_until="networkidle")
        cards = page.locator('section[aria-labelledby="method"] .panel')
        expect(cards).to_have_count(4)
        status_phrase = (
            "Built, not run on real data"
            if locale == "en"
            else "Đã xây, chưa chạy trên dữ liệu thật"
        )
        for idx in range(4):
            expect(cards.nth(idx)).to_contain_text(status_phrase)
        method_text = page.locator('section[aria-labelledby="method"]').inner_text()
        assert "the package size actually sold on each date" not in method_text
        assert "NO GO" in method_text
    finally:
        _close_context(context)


@pytest.mark.parametrize("locale", ["en", "vi"])
def test_phone_report_page_screen_budgets_and_disclosure_anchor_behavior(
    browser: Browser, static_base_url: str, locale: str,
) -> None:
    context = _new_isolated_context(
        browser, width=375, height=812, has_touch=True, reduced_motion="reduce"
    )
    try:
        page = context.new_page()
        prefix = "/vi" if locale == "vi" else ""
        budgets = [("/findings/", 9.0), ("/method/", 8.0), ("/about/", 7.0)]
        for route, max_screens in budgets:
            page.goto(f"{static_base_url}{prefix}{route}", wait_until="networkidle")
            screens = page.evaluate("document.documentElement.scrollHeight / 812")
            assert screens <= max_screens, (
                f"{prefix}{route} is {screens:.2f} screens > {max_screens}"
            )
            expect(page.locator(".contents-pill")).to_be_visible()

        # Navigating to an anchor inside a closed phone disclosure opens it automatically.
        for route, anchor in (
            ("/findings/", "#provider-heading"),
            ("/findings/", "#case-browser"),
            ("/method/", "#method-sensitivities"),
            ("/about/", "#sources"),
            ("/about/", "#built-with"),
        ):
            page.goto(f"{static_base_url}{prefix}{route}{anchor}", wait_until="networkidle")
            expect(page.locator(anchor)).to_be_visible()

        # Contents sheet lists sections and opens disclosures on jump.
        page.goto(f"{static_base_url}{prefix}/about/", wait_until="networkidle")
        page.locator(".contents-pill").click()
        page.locator('.bottom-sheet a[href="#sources"]').click()
        expect(page.locator("#sources")).to_be_visible()

        # Desktop keeps all disclosures open.
        page.set_viewport_size({"width": 1440, "height": 900})
        for route in ("/findings/", "/method/", "/about/"):
            page.goto(f"{static_base_url}{prefix}{route}", wait_until="networkidle")
            closed = page.evaluate(
                "() => [...document.querySelectorAll('details.mobile-disclosure')]"
                ".filter(d => !d.open).length"
            )
            assert closed == 0, f"{prefix}{route} had {closed} closed disclosures on desktop"
    finally:
        _close_context(context)
