# Legacy and Sibling Repository Audit

This document audits every file in `01_legacy_shrinkflation.zip` and every relevant module group in `02_macro_event_lab.zip`. Verdicts are **keep** (reuse as is), **port** (reuse the logic and rewrite to the new architecture), or **drop** (superseded or out of scope).

## 1. Legacy Repository (`01_legacy_shrinkflation.zip`)

| File or Component | Verdict | Reason |
| --- | --- | --- |
| `LICENSE` | Keep | MIT License copyright 2026 Thien An Nguyen remains valid for the rebuilt repository. |
| `src/unit_normalizer.py` | Port | Reuse conversion tables and multi-pack parsing in `services/streaming/unit_normalizer.py`, fix the `l` before `lb` regex bug using longest-unit-first ordering with word boundaries, add `pack of N` and blueprint cases, store base units (`g`, `ml`, `ct`), and cover with pytest. |
| `src/kroger_crawler.py` | Port | Reuse OAuth2 client credentials, 1-indexed pagination, 401 refresh, and raw-before-DB landing in `services/ingestion/kroger_client.py`; replace direct Postgres inserts with a Kafka producer. |
| `src/sfi_calculator.py` | Port | Reuse the LAG rule (weight drop over 1 percent with non-falling price) and monthly SFI aggregation in `services/ml/baseline_detector.py` as the transparent benchmark for the flagship model. |
| `README.md` | Port | Rewrite bilingually (English and Vietnamese) for the Enterprise Edition while keeping the opening observation and Hypotheses H1 and H2 as research questions. |
| `raw_data_sample/*.json` | Port | Move all five category slices (beverages, dairy, household, personal care, snacks) into `tests/fixtures/raw_data_sample/` as unit parser and ingestion fixtures. |
| `outputs/sfi_monthly.csv` | Port | Move into `tests/fixtures/outputs/` as a regression fixture for the baseline SFI aggregation. |
| `outputs/shrinkflation_events.csv` | Port | Move into `tests/fixtures/outputs/` as a regression fixture for the baseline LAG detector. |
| `sql/schema.sql` | Drop | Superseded by PostgreSQL SCD Type 2 migrations (`db/postgres/`), Cassandra CQL (`db/cassandra/`), and the Redis key specification (`db/redis/`). |
| `.github/workflows/weekly_crawl.yml` | Drop | Superseded by `.github/workflows/ci.yml` (lint, tests, compose validation, web typecheck and build, emoji guard) and an optional scheduled workflow. |
| `requirements.txt` | Drop | Superseded by `pyproject.toml` with Python 3.11+, Pydantic v2, ruff, mypy, and service-level dependency groups. |
| `.env.example` | Drop | Replaced by a clean `.env.example` containing only empty key names for the new polyglot stack (Kafka, Postgres, Cassandra, Redis, MLflow, FRED, Kroger). |
| `.gitignore` | Drop | Replaced by a monorepo `.gitignore` covering Python, Node.js, Next.js, Docker volumes, and local data layers. |
| Neon.tech, SQLAlchemy direct pipeline, Streamlit plan | Drop | Superseded by the Enterprise Edition stack (Kafka, Spark, Postgres SCD2, Cassandra, Redis, FastAPI, Next.js). |

## 2. Sibling Repository (`02_macro_event_lab.zip`)

| Module or Area | Verdict | Reason |
| --- | --- | --- |
| `pipeline/src/macro_event_lab/pit.py`, `timemachine.py`, `first_release.py`, `sources/alfred.py` | Port | Re-implement the two-clock point-in-time contract (`observation_date` and `available_at`) in `services/ml/macro_bridge/` so features never read macro rows with `available_at > forecast_time`. |
| `pipeline/src/macro_event_lab/raw_store.py`, `run_manifest.py`, `build.py`, `gold.py` | Port | Re-implement gzipped SHA-256 content-addressed raw landing with a JSONL run manifest and secret parameter redaction in `services/ingestion/raw_landing.py`. |
| `pipeline/src/macro_event_lab/arena/conformal.py`, `calibration.py`, `tests/test_aci_contract.py` | Port | Use split conformal half-width and adaptive coverage tracking as the contract template for `services/ml/cqr.py`. |
| `pipeline/src/macro_event_lab/arena/boosting.py`, `arena/selection.py` | Port | Use walk-forward validation and LightGBM training structure as the contract template for `services/ml/train.py`. |
| `pipeline/src/macro_event_lab/monitoring.py`, `arena/metrics.py` | Port | Use rolling window coverage monitoring with a Wilson interval and breach flag as the contract template for `services/ml/monitoring.py`. |
| `pipeline/src/macro_event_lab/freshness.py`, `quality.py`, `status_export.py` | Port | Reuse source freshness and data quality check concepts to feed the UI freshness status chip and MLOps health panel. |
| `pipeline/src/macro_event_lab/ledger.py`, `ledger_track.py` | Port | Re-implement the SHA-256 hash-chained append-only ledger contract for immutable Buy/Wait call logging in `services/ml/buy_wait.py`. |
| `CLAIMS.md`, `pipeline/src/macro_event_lab/verify.py`, `tests/test_claims_verify.py` | Port | Adopt the verifiable-claims discipline in `docs/MODEL_CARD.md` and CI verification scripts. |
| `pipeline/tests/` (Hypothesis, mutation guards, independent checks) | Port | Adopt property-based leakage tests (Hypothesis) and independent-calculation cross-checks in `tests/`. |
| `web/scripts/sync-data.mjs`, `web/src/data/publicData.ts` | Port | Inspected to document the exact Macro Event Lab export contract in `docs/MACRO_BRIDGE.md`; not copied as code. |
| `web/DESIGN_BRIEF.md` (5 selected UX habits only) | Port | Adopt only sentence-style chart titles with source lines and Table toggles, hover/focus glossary tooltips, 375px/320px mobile-first discipline, `prefers-reduced-motion` compliance, and compact freshness chips. |
| Kalshi, prediction markets, FOMC, GDP nowcasting, reactions, SPF, French factors | Drop | Out of scope for retail price integrity. |
| PyMC, Bayesian models (`bayesian.py`, `joint_bayesian.py`), Chronos2, TimesFM | Drop | Violates the single flagship model architecture (Conformalized Quantile LightGBM + TreeSHAP). |
| SQL workbench (`web/sql/`), author forecast, notes pages, mascot, logos, brand files | Drop | Product-specific to Macro Event Lab and must not be reused. |
| React + Vite SPA, light-first blue palette, hand-drawn icons, release file reveal | Drop | Replaced by a distinct Next.js App Router dark-first Aquamarine terminal UI with Lucide icons. |
