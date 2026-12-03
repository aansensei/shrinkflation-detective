# Architectural Decisions and Assumptions

Every decision made without waiting for interactive confirmation is recorded here.

## 1. Repository and Build Assumptions

1. **Monorepo layout:** Adopted the exact layout specified in the handoff brief (`db/`, `services/ingestion/`, `services/streaming/`, `services/ml/`, `services/api/`, `apps/web/`, `brand/`, `docs/`, `tests/`, `scripts/`).
2. **Python packaging:** Consolidated Python dependencies into a single root `pyproject.toml` with optional dependency groups (`dev`, `api`, `ingestion`, `streaming`, `ml`) targeting Python 3.11+, Pydantic v2, ruff (line length 100), and mypy.
3. **Environment variables:** `.env.example` lists every required variable name with an empty value. No default secrets or credentials exist anywhere in the repository or compose files.
4. **Windows WSL2 Docker footprint:** `docker-compose.yml` uses three profiles (`core`, `streaming`, `full`). Cassandra heap is capped at `512M` (`MAX_HEAP_SIZE=512M`, `HEAP_NEWSIZE=128M`), Kafka runs in single-node KRaft mode without Zookeeper, and every container defines memory limits and healthchecks.

## 2. FRED Series Verification

All six macro series identifiers used by `services/ml/macro_bridge/` were verified directly against FRED (`https://fred.stlouisfed.org/series/<ID>`) on 2026-12-02:

| Series ID | Verified FRED Title | Frequency and Units | Source Status |
| --- | --- | --- | --- |
| `CPIAUCSL` | Consumer Price Index for All Urban Consumers: All Items in U.S. City Average | Monthly, Index 1982-1984=100, SA | Present in Macro Event Lab |
| `CPILFESL` | Consumer Price Index for All Urban Consumers: All Items Less Food and Energy in U.S. City Average | Monthly, Index 1982-1984=100, SA | Present in Macro Event Lab |
| `CUSR0000SAH1` | Consumer Price Index for All Urban Consumers: Shelter in U.S. City Average | Monthly, Index 1982-1984=100, SA | Present in Macro Event Lab |
| `CUSR0000SAF11` | Consumer Price Index for All Urban Consumers: Food at Home in U.S. City Average | Monthly, Index 1982-1984=100, SA | Added for retail grocery alignment |
| `PPIACO` | Producer Price Index by Commodity: All Commodities | Monthly, Index 1982=100, NSA | Added for Hypothesis H1 (cost push) |
| `WPSFD49207` | Producer Price Index by Commodity: Final Demand: Finished Goods | Monthly, Index 1982=100, SA | Added for Hypothesis H1 (finished goods) |

## 3. Unit Normalizer Assumptions

1. **Base storage units:** Solid mass is stored in grams (`g`), liquid volume in milliliters (`ml`), and discrete count items in count (`ct`).
2. **Display unit prices:** Derived helpers compute `$/oz` (from `g`), `$/fl oz` and `$/ml` (from `ml`), and `$/count` (from `ct`) for UI and API responses while preserving base `price_per_100_base` for cross-SKU comparisons.
3. **Slash-delimited Kroger strings:** Legacy Kroger fixtures contain strings such as `4 ct / 12 fl oz` and `6 pk / 12 fl oz`. The parser multiplies the pack count by the per-item volume or weight when a count precedes a slash and a mass/volume follows (`4 * 12 fl oz = 48 fl oz`). Strings such as `100 fl oz / 100 loads` prioritize the leading physical measure (`100 fl oz`).
4. **Fractional sizes:** Legacy fixtures contain `1/2 gal`. The parser supports simple fractions (`1/2`, `1/4`, `3/4`) before a unit.
5. **Legacy `quart` anomaly:** In the legacy normalizer, `quart` was accidentally placed in `UNIT_TO_COUNT`. In the ported normalizer, `quart` and `quarts` map to milliliters (`946.353 ml`), matching `qt`.

## 4. Frontend Stack and Pinned Versions

Package versions in `apps/web/package.json` were checked against npm on 2026-12-02 and pinned to exact versions:

- `next`: `16.4.6`
- `react` and `react-dom`: `19.3.1`
- `tailwindcss` and `@tailwindcss/postcss`: `4.3.5`
- `lucide-react`: `1.86.0` (chosen icon family; see `docs/decisions/ADR-002-icon-family.md`)
- `@tanstack/react-table`: `8.21.3` (the table code uses the v8 API: `useReactTable`, `getCoreRowModel`. Version 9 renamed these, so a migration is a separate task)
- `echarts`: `6.1.0`
- `cmdk`: `1.1.1`
- `clsx`: `2.1.1`
- `tailwind-merge`: `3.7.2`
- `typescript`: `7.0.2` (latest tag on the npm registry, checked with `npm view`)
- `@types/react`: `19.3.3`, `@types/react-dom`: `19.3.0`, `@types/node`: `26.6.11`

## 5. Brand and Icon Decisions

1. **Icon family:** Selected **Lucide** (`lucide-react` `1.86.0`) because it is actively maintained (published within hours of this build), MIT-licensed, tree-shakeable as React SVG components, and uses a clean uniform stroke geometry that matches the sharp terminal aesthetic.
2. **Logo concept:** Produced three geometric concepts in `brand/concepts/` (`concept-1-fedora-a.svg`, `concept-2-lens-a.svg`, `concept-3-brim-a.svg`). Selected **Concept 2 (Magnifier Lens A)** because the capital A remains unmistakably legible at 16px while the circular lens ring and diagonal handle frame the letter cleanly without hiding its crossbar.
3. **Favicon rasterization:** `brand/build_icons.py` uses Pillow (`PIL`, verified installed in this environment) with 4x supersampled geometric rendering (and optional CairoSVG support when installed) to generate every PNG, multi-resolution ICO, and OG social image deterministically.

## 6. Sample Data Honesty

All products, brands, and retailers displayed in the initial UI (`apps/web/src/mocks/`) are strictly fictional (for example, Northvale Pantry, Harborlight Dairy, Copperfield Goods, Pinecrest Market, Lakeview Mart). Real Kroger raw fixtures live only in `tests/fixtures/` for parser and baseline-detector verification and are never displayed with fabricated shrinkflation events.

## 7. Sandbox Verification Limits

This build environment runs Python 3.11.2, Node.js 18.20.4, and Pillow 11.1.0 without outbound internet access or pre-installed `pytest`, `ruff`, `mypy`, `docker`, or `node_modules`. Therefore:

- Python syntax (`python3 -m compileall`), YAML structure validation of `docker-compose.yml`, emoji scanning (`node scripts/check_no_emoji.mjs`), icon rasterization (`python3 brand/build_icons.py`), and direct execution of all unit tests via Python are run locally.
- `ruff check`, `pytest`, `docker compose config`, `npm run typecheck`, and `npm run build` are reported honestly as **not run** in this offline sandbox and are wired into `.github/workflows/ci.yml` for execution after cloning.

## 8. Open collection scope

The owner delegated source selection for a larger and richer dataset. The daily
collector therefore uses the official Open Prices public exports across countries
and currencies. Stable provider IDs preserve edits and retirements. Product size
metadata describes the collection snapshot and is never used as a historical
size label for an earlier price. The independently downloaded UK dataset remains
a price-history reference, separate from the ODbL archive. See
[open data collection](OPEN_DATA_COLLECTION.md) for provenance and recovery rules.
