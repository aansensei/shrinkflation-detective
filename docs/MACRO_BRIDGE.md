# Macro Event Lab Bridge Contract

This document defines the point-in-time integration contract between **Shrinkflation Detective** (`services/ml/macro_bridge/`) and the sibling repository **Macro Event Lab** (`aansensei/macro-event-lab`).

## 1. Two-Clock Point-in-Time Rule

Every macro observation carries two timestamps:

- `observation_date`: The economic reference period the value describes (for example, `2026-09-01` for September 2026 CPI).
- `available_at`: The UTC timestamp when that vintage first became public knowledge (for example, `2026-10-14T12:30:00Z` at 08:30 America/New_York on release day, or end-of-day America/New_York for off-calendar revisions, matching `macro_event_lab/pit.py`).

**Leakage invariant:** When building features for a retail price forecast made at `forecast_time`, `PointInTimeMacro.get_asof(series_id, forecast_time)` returns only rows satisfying `available_at <= forecast_time`. When multiple vintages exist for the same `observation_date`, only the latest vintage with `available_at <= forecast_time` is returned.

## 2. Python Interface and Adapters

Implemented in `services/ml/macro_bridge/`:

- `PointInTimeMacro` (Protocol / ABC): exposes `get_asof(series_id: str, forecast_time: datetime) -> list[MacroObservation]` and `latest_value(series_id: str, forecast_time: datetime) -> MacroObservation | None`.
- `LocalParquetMacro`: reads Macro Event Lab silver (`alfred_observations.parquet`) or gold parquet exports from the directory set in `MACRO_EVENT_LAB_DATA_DIR`. Filters strictly on `known_from <= forecast_time` (mapped to `available_at`).
- `AlfredMacro`: fetches vintage observations directly from the FRED/ALFRED API (`realtime_start=1776-07-04`, `realtime_end=9999-12-31`) using `FRED_API_KEY` from the environment. Needed for PPI and food-at-home series not yet ingested by Macro Event Lab.
- `FixtureMacro`: deterministic in-memory and JSON-backed adapter used by unit tests, Hypothesis leakage tests, and the sample API mode.

## 3. Supported Series

| Series ID | Role in Shrinkflation Detective | Available in Macro Event Lab |
| --- | --- | --- |
| `CPIAUCSL` | Headline US CPI (all items) | Yes |
| `CPILFESL` | Core US CPI (less food and energy) | Yes |
| `CUSR0000SAH1` | Shelter CPI (reference context) | Yes |
| `CUSR0000SAF11` | Food at Home CPI (direct grocery benchmark) | No (fetch via `AlfredMacro`) |
| `PPIACO` | All Commodities PPI (Hypothesis H1 cost push) | No (fetch via `AlfredMacro`) |
| `WPSFD49207` | Final Demand Finished Goods PPI (Hypothesis H1) | No (fetch via `AlfredMacro`) |

## 4. Macro Event Lab Public File Contract (Inspected from Source)

Inspection of `web/scripts/sync-data.mjs` and `web/src/data/publicData.ts` in `02_macro_event_lab.zip` shows how Macro Event Lab publishes static web JSON:

1. The Python pipeline writes JSON bundles into `$MEL_DATA_DIR/web` (full build, checked via `manifest.json`) or `$MEL_DATA_DIR/web_public` (public edition, checked via `arena.json`). If `MEL_DATA_DIR` is unset, it defaults to `<macro-event-lab>/data`.
2. `web/scripts/sync-data.mjs` copies that directory into `web/public/data` (which is gitignored) so the static frontend can fetch `${BASE_URL}data/<name>.json`.
3. `web/src/data/publicData.ts` enforces strict runtime validation on those JSON files (non-empty strings, valid `YYYY-MM-DD` dates, non-negative integers, unique IDs).

**Clarification on public URLs:** Neither `sync-data.mjs` nor `publicData.ts` hardcodes a stable public base URL or raw parquet download endpoint for `alfred_observations`. The public web JSON files are presentation bundles (`arena.json`, `manifest.json`, `status.json`), not raw bitemporal ALFRED tables. Therefore:

- Do **not** assume or hardcode a remote GitHub Pages URL for parquet ingestion.
- Use `LocalParquetMacro` pointing at a local clone or shared volume of Macro Event Lab's silver layer (`MEL_DATA_DIR/silver/alfred_observations.parquet`), or use `AlfredMacro` with `FRED_API_KEY` directly for full bitemporal vintages across all six series.
