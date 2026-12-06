# Browser acceptance harness

This directory contains the repository-owned Playwright browser acceptance suite
for the built static Next.js export (`apps/web/out`) mounted at
`/shrinkflation-detective`. It replaces external machine-specific scripts and
uses no local user paths, host browser profiles, secrets or fixed ports.

## Setup

Install Python 3.11 dev + optional browser dependencies and Chromium:

```bash
python -m pip install -e ".[dev,browser]"
python -m playwright install chromium
```

## Build and run

1. Ensure the public snapshot exists at `apps/web/public/data/open-prices.json`
   (either the frozen test snapshot or an export from `python -m services.ingestion.web_catalog`).
2. Build the static Pages export:

```bash
npm --prefix apps/web ci
GITHUB_PAGES=true NEXT_PUBLIC_USE_MOCK_DATA=true npm --prefix apps/web run build -- --webpack
```

3. Run the browser acceptance suite against the built static export:

```bash
python -m pytest e2e/test_browser_acceptance.py -q
```

`e2e/static_server.py` binds to `127.0.0.1:0` (ephemeral free port), mounts
`apps/web/out` at `/shrinkflation-detective`, and verifies that
`out/data/open-prices.json` matches `apps/web/public/data/open-prices.json`.
Every test runs in a fresh isolated browser context so real browser storage is
never touched.

## Covered interaction matrix

| Check | Locales | Themes | Viewports (px) | Coverage |
| --- | --- | --- | --- | --- |
| Responsive layout, overflow, console/runtime errors, diacritics, floating control clearance | EN, VI | Light, Dark | 320, 360, 390, 430, 768, 1440 | `/`, `/vi/`, `/shop/`, `/vi/shop/`, `/wall/`, `/vi/history/`, `/vi/macro-health/` |
| Overview story, loupe shelf, keyboard, pointer drag, resize, reduced motion, back-to-top | EN, VI | Light (reduced motion) | 1440 -> 390 resize | `#story`, all 6 `#shelf` cards, inspect-all, keys `1`-`6`, arrows, `Enter` focus, `#verified-case-evidence`, `button.back-to-top` |
| Personal Price Book CRUD, persistence, import/export dedup, corruption recovery, Task 1 history | EN, VI | Light | 360 | `localStorage` (`sd-price-book-v1`), `#price-book-history` decomposition, edit/delete confirmation, malformed JSON/storage recovery |

## CI policy

Browser acceptance runs only in the opt-in `.github/workflows/browser_acceptance.yml`
workflow (`workflow_dispatch` or focused PRs modifying `apps/web/**` or `e2e/**`).
It is never attached to `daily_crawl.yml` or non-web pushes. Timeouts are bounded
to 15 minutes and failure artifacts are retained for at most 7 days.

An explicit browser run fails if the build, expected snapshot or browser dependency
is missing; skipped checks are not an acceptance pass. SD_BROWSER_EXECUTABLE can
optionally select an installed compatible browser. The default uses Playwright's
managed Chromium. Failures save isolated-context screenshots and traces to
ignored e2e/artifacts/. No personal browser profile is used.
