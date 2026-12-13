# Human Evidence Operating Runbook

This runbook documents the exact offline commands, input formats, output paths, and stop conditions for the three human-dependent evidence workflows. Keep all private grading sheets, session logs, notes, and evaluator keys out of tracked repository directories (`apps/web/`, `services/`, `docs/`, `.github/`, `scripts/`, `tests/`, `e2e/`).

## 1. Original 60-Event USDA FDC Package-Size Sheet

The frozen sample metadata lives in `services/package_sizes/verification_manifest.json` (60 stratified events across 719 population events). Never edit the manifest or overwrite any pre-existing private sheet.

### Export a fresh ungraded CSV copy

```powershell
python -m services.package_sizes.precision --export-blank-sheet ..\private-evidence\fdc_60_sheet_copy.csv
```

- Fails closed if the output path already exists or points inside a tracked repository directory.
- Produces 60 rows containing all immutable event fields plus blank `owner_verdict` and `owner_notes`.

### Grade and score the completed copy

Fill `owner_verdict` for every row with exactly `real`, `false`, or `unsure`, and optional reasoning in `owner_notes`. Never edit any immutable column (`stratum`, `event_id`, `gtin_normalized`, `parsed_before`, `parsed_after`, `unit`, `change_pct`, `direction`, raw weights, dates, or URLs).

```powershell
python -m services.package_sizes.precision --sheet ..\private-evidence\fdc_60_sheet_copy.csv --output ..\private-evidence\fdc_60_score.json
```

Stop conditions:
- Incomplete sheets, missing strata, duplicate IDs, invalid verdict values, or any edit to immutable columns cause `precision.py` to exit with a validation error before scoring.
- Never extrapolate precision claims until all 60 verdicts are filled and validated cleanly.

## 2. Prospective Two-Arm Matching Review Study

Matched candidate evaluation remains in `shadow_only` until a post-cutoff blind review study has timed operator sessions and complete independent adjudications. Never share `evaluator_manifest.json` with operators or adjudicators.

### Inputs and separated artifacts

Latest `ML Readiness Assessment` workflow runs upload separated artifacts when support gates pass (`budget_per_arm = 12`, minimum 3 components per arm):
- Reviewer artifact: `matching-reviewer-pack-<run_id>` containing `blind_review_pack.json`
- Evaluator artifact: `matching-evaluator-<run_id>` containing `evaluator_manifest.json`

To inspect or build locally from a local state capture:

```powershell
python -m services.ml.matching.cli build-review-study --study-id prospective-local --study-mode prospective --prospective-manifest services/ml/matching/prospective_manifest.v2.json --budget-per-arm 12 --out-dir ..\private-evidence\study
```

### Step A: Timed operator review in the UI

1. Give the operator only `blind_review_pack.json`.
2. Load `blind_review_pack.json` in the blind review study mode on the site, review items sequentially without skipping ahead, record pauses truthfully, and export the completed `BlindReviewSessionExport` JSON (stored as `..\private-evidence\operator_session.json`).

### Step B: Blinded independent adjudication sheet intake

1. Export a worksheet solely from `blind_review_pack.json` (never passing `evaluator_manifest.json`):

```powershell
python -m services.ml.matching.cli export-adjudication-sheet --pack ..\private-evidence\study\blind_review_pack.json --out ..\private-evidence\adjudication_sheet.csv
```

2. An independent adjudicator fills `decision` (`comparable_variant`, `coexisting_package_size`, `different_variant`, `confirmed_successor`, `unknown`, `skip`, or `disagreement`), `rationale` (5 to 1000 chars), `adjudicator_id`, UTC ISO-8601 `recorded_at`, optional `active_duration_ms`, and `evidence_case_id` + `evidence_confirmed=true` when selecting `confirmed_successor`.
3. Validate and convert the completed CSV into an authenticated `ReviewEventBundle`:

```powershell
python -m services.ml.matching.cli import-adjudication-sheet --pack ..\private-evidence\study\blind_review_pack.json --sheet ..\private-evidence\adjudication_sheet.csv --out ..\private-evidence\adjudication_bundle.json
```

### Step C: Cluster analysis and non-overclaim gates

Combine `blind_review_pack.json`, private `evaluator_manifest.json`, operator session(s), and independent adjudication bundle:

```powershell
python -m services.ml.matching.cli analyze-review-study --pack ..\private-evidence\study\blind_review_pack.json --manifest ..\private-evidence\study\evaluator_manifest.json --session ..\private-evidence\operator_session.json --adjudication ..\private-evidence\adjudication_bundle.json --out ..\private-evidence\study_analysis.json
```

Stop conditions:
- `can_support_inference` stays `false` and `p`-values / CIs remain `null` if `study_mode != "prospective"`, operator order deviates (`protocol_order_deviation`), global top-K truncation is active (`ranking_dependent_global_truncation_unidentifiable`), components per arm fall below 3, or independent adjudications are incomplete (`incomplete_independent_adjudication`).
- `promotion_gate_status` always stays `"shadow_only"`.

## 3. Three-Task Shopper Usability Pilot

Run this protocol against the live EN/VI shopping workspace with anonymized participant IDs using the fixed task script in `docs/SHOPPER_PILOT.md`.

### Generate a blank session CSV

```powershell
python -m services.automation.shopper_pilot --init-csv ..\private-evidence\shopper_pilot_sessions.csv --sessions pilot-01,pilot-02,pilot-03,pilot-04,pilot-05 --locale vi --viewport 402x874 --source-commit <short-sha>
```

### Validate and summarize recorded attempts

Record `completed`, `answer_correct`, `help_required`, `active_seconds`, `coverage_limit_understood`, and private `notes`. Keep unmeasured fields blank instead of entering guesses or zeros.

```powershell
python -m services.automation.shopper_pilot --csv ..\private-evidence\shopper_pilot_sessions.csv --output ..\private-evidence\shopper_pilot_summary.json
```

Stop conditions:
- Duplicate `(session_id, task_id, attempt)` keys, invalid booleans, `completed=false` paired with `answer_correct=true`, or writing inside tracked directories fail immediately.
- Five formative sessions diagnose usability and comprehension issues only; do not generalize completion rates or accuracy to all shoppers.
