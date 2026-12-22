# Human Evidence Operating Runbook

This runbook documents the exact offline commands, input formats, output paths, and stop conditions for the three human-dependent evidence workflows. Keep all private grading sheets, session logs, notes, and evaluator keys out of tracked repository directories (`apps/web/`, `services/`, `docs/`, `.github/`, `scripts/`, `tests/`, `e2e/`).

Run all commands from the repository root in PowerShell. Use a private directory outside this repository. Never reuse a prospective pack for practice after seeing its items.

Use the repository virtual environment (Python 3.11 or later) so the system Python cannot silently select incompatible dependencies. Run this first in the same PowerShell session:

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python --version
```

## 1. Original 60-Event USDA FDC Package-Size Sheet

The frozen sample metadata lives in `services/package_sizes/verification_manifest.json` (60 stratified events across 719 population events). Never edit the manifest or overwrite any pre-existing private sheet. The original sample was graded by the owner and its aggregate precision is published. The second wave of 120 events is graded too, and the combined aggregate is published through the gate in the [second wave plan](PRECISION_WAVE2_PLAN.md). The wave 1 publisher rewrites the README precision sentences with wave 1 figures, so run the combined publisher after it.

### Export a fresh ungraded CSV copy

```powershell
& $python -m services.package_sizes.precision --export-blank-sheet ..\private-evidence\fdc_60_sheet_copy.csv
```

- Fails closed if the output path already exists or points inside a tracked repository directory.
- Produces 60 rows containing all immutable event fields plus blank `owner_verdict` and `owner_notes`.

### Step 1: Grade the copy

Fill `owner_verdict` for every row with exactly `real`, `false`, or `unsure`, and optional reasoning in `owner_notes`. Never edit any immutable column (`stratum`, `event_id`, `gtin_normalized`, `parsed_before`, `parsed_after`, `unit`, `change_pct`, `direction`, raw weights, dates, or URLs).

### Step 2: Score the completed copy

```powershell
& $python -m services.package_sizes.precision --sheet ..\private-evidence\fdc_60_sheet_copy.csv --output ..\private-evidence\fdc_60_score.json
```

Stop conditions:
- Incomplete sheets, missing strata, duplicate IDs, invalid verdict values, or any edit to immutable columns cause `precision.py` to exit with a validation error before scoring.
- Never extrapolate precision claims until all 60 verdicts are filled and validated cleanly.

### Step 3: Prepare the measured publication

Only after the owner completes the real sheet and scoring succeeds:

```powershell
& $python -m services.package_sizes.publish_precision --sheet ..\private-evidence\fdc_60_sheet_copy.csv --score ..\private-evidence\fdc_60_score.json
```

The command runs the exact scorer again, verifies the manifest hash, sample, strata and complete score, and prepares `apps/web/public/data/package-size-precision.json` plus the README precision sentences. No verdict rows, notes or stratum-level results enter the public artifact. The frozen study provenance remains unchanged. No network publication takes place. Review both files before any owner-approved deployment. Missing or invalid precision data on the site means unmeasured.

## 2. Prospective Two-Arm Matching Review Study

Matched candidate evaluation remains in `shadow_only` until a post-cutoff blind review study has timed operator sessions and complete independent adjudications. Never share `evaluator_manifest.json` with operators or adjudicators.

### Pack and assignment key stay local

The `ML Readiness Assessment` workflow reports whether the support gates pass (`budget_per_arm = 12`, minimum 3 components per arm) but uploads neither a reviewer pack nor an evaluator manifest, because this repository is public and any signed in GitHub user can download workflow artifacts. Build the pack locally with the commands below and keep `evaluator_manifest.json` in the private directory.

### Freshness check and pack preparation

Use the newest successful main collection run, not the historical local archive. Download into a new private directory. This step makes no change to the cutoff or budget and does not dispatch anything. Stop on every nonzero exit code.

```powershell
$repo = 'aansensei/shrinkflation-detective'
$run = gh run list --repo $repo --workflow daily_crawl.yml --branch main --status success --limit 20 --json databaseId,event --jq '[.[] | select(.event == "schedule" or .event == "workflow_dispatch")] | .[0].databaseId // empty'
if ($LASTEXITCODE -ne 0 -or -not $run) { throw 'No verified current collection available' }
$private = Join-Path (Split-Path (Get-Location).Path -Parent) 'private-evidence'
$fresh = Join-Path $private ("collection-" + $run)
if (Test-Path -LiteralPath $fresh) { throw 'Choose a new private collection directory' }
New-Item -ItemType Directory -Path $fresh | Out-Null
$runFile = Join-Path $fresh 'selected-run.json'
$artifactsFile = Join-Path $fresh 'selected-artifacts.json'
$runJson = gh api "repos/$repo/actions/runs/$run"
if ($LASTEXITCODE -ne 0) { throw 'Run lookup failed' }
[IO.File]::WriteAllText($runFile, ($runJson -join "`n"))
$artifactJson = gh api "repos/$repo/actions/runs/$run/artifacts"
if ($LASTEXITCODE -ne 0) { throw 'Artifact lookup failed' }
[IO.File]::WriteAllText($artifactsFile, ($artifactJson -join "`n"))
& $python -m services.ingestion.workflow_gates --purpose publication --repository $repo --run-file $runFile --artifacts-file $artifactsFile --requested-run-id $run
if ($LASTEXITCODE -ne 0) { throw 'Collection provenance not verified' }
gh run download $run --repo $repo --name open-prices-state --dir $fresh
if ($LASTEXITCODE -ne 0) { throw 'State download failed' }
$state = Join-Path $fresh 'state.sqlite3'
$captures = Join-Path $fresh 'matching/captures'
$sha = (Get-FileHash -LiteralPath $state -Algorithm SHA256).Hash.ToLowerInvariant()
$manifest = 'services/ml/matching/prospective_manifest.v2.json'
& $python -m services.ml.matching.cli study-readiness --study-id "prospective-$run" --study-mode prospective --capture-dir $captures --expected-state-sha256 $sha --prospective-manifest $manifest --verify-code-digests --budget-per-arm 12 --out (Join-Path $private 'study-readiness.json')
if ($LASTEXITCODE -ne 0) { throw 'Readiness blocked. Do not build a pack.' }
& $python -m services.ml.matching.cli build-review-study --study-id "prospective-$run" --study-mode prospective --capture-dir $captures --expected-state-sha256 $sha --prospective-manifest $manifest --verify-code-digests --budget-per-arm 12 --out-dir (Join-Path $private 'study')
if ($LASTEXITCODE -ne 0) { throw 'Pack build blocked' }
```

Inspect `study-readiness.json` for eligible products, candidates, components, exclusions and reasons. If no matching fresh capture exists, stop rather than inventing availability or using old archives. Never use inspected pilot labels as holdout data. See the [bilingual reviewer guide](REVIEWER_GUIDE.md). The browser session is only local operator review; independent adjudication uses the separate blind CSV.

### Step A: Timed operator review in the UI

1. Give the operator only `blind_review_pack.json`.
2. Load `blind_review_pack.json` in the blind review study mode on the site, review items sequentially without skipping ahead, record pauses truthfully, and export the completed `BlindReviewSessionExport` JSON (stored as `..\private-evidence\operator_session.json`).

### Step B: Blinded independent adjudication sheet intake

1. Export a worksheet solely from `blind_review_pack.json` (never passing `evaluator_manifest.json`):

```powershell
& $python -m services.ml.matching.cli export-adjudication-sheet --pack ..\private-evidence\study\blind_review_pack.json --out ..\private-evidence\adjudication_sheet.csv
```

2. An independent adjudicator fills `decision` (`comparable_variant`, `coexisting_package_size`, `different_variant`, `confirmed_successor`, `unknown`, `skip`, or `disagreement`), `rationale` (5 to 1000 chars), `adjudicator_id`, UTC ISO-8601 `recorded_at`, optional `active_duration_ms`, and `evidence_case_id` + `evidence_confirmed=true` when selecting `confirmed_successor`.
3. Validate and convert the completed CSV into an authenticated `ReviewEventBundle`:

```powershell
& $python -m services.ml.matching.cli import-adjudication-sheet --pack ..\private-evidence\study\blind_review_pack.json --sheet ..\private-evidence\adjudication_sheet.csv --out ..\private-evidence\adjudication_bundle.json
```

### Step C: Cluster analysis and non-overclaim gates

Combine `blind_review_pack.json`, private `evaluator_manifest.json`, operator session(s), and independent adjudication bundle:

```powershell
& $python -m services.ml.matching.cli analyze-review-study --pack ..\private-evidence\study\blind_review_pack.json --manifest ..\private-evidence\study\evaluator_manifest.json --session ..\private-evidence\operator_session.json --adjudication ..\private-evidence\adjudication_bundle.json --out ..\private-evidence\study_analysis.json
```

Stop conditions:
- `can_support_inference` stays `false` and `p`-values / CIs remain `null` if `study_mode != "prospective"`, operator order deviates (`protocol_order_deviation`), global top-K truncation is active (`ranking_dependent_global_truncation_unidentifiable`), components per arm fall below 3, or independent adjudications are incomplete (`incomplete_independent_adjudication`).
- `promotion_gate_status` always stays `"shadow_only"`.

## 3. Three-Task Shopper Usability Pilot

Run this protocol against the live EN/VI shopping workspace with anonymized participant IDs using the [bilingual facilitator sheet](SHOPPER_FACILITATOR.md) and fixed [protocol](SHOPPER_PILOT.md).

### Generate a blank session CSV

```powershell
$sourceCommit = Read-Host "Enter the verified deployed source commit (7 to 40 hex characters)"
& $python -m services.automation.shopper_pilot --init-csv ..\private-evidence\shopper_pilot_sessions.csv --sessions "pilot-01,pilot-02,pilot-03,pilot-04,pilot-05" --locale vi --viewport 402x874 --source-commit $sourceCommit
```

### Validate and summarize recorded attempts

Record `completed`, `answer_correct`, `help_required`, `active_seconds`, `coverage_limit_understood`, and private `notes`. Keep unmeasured fields blank instead of entering guesses or zeros.

```powershell
& $python -m services.automation.shopper_pilot --csv ..\private-evidence\shopper_pilot_sessions.csv --output ..\private-evidence\shopper_pilot_summary.json
```

Stop conditions:
- Duplicate `(session_id, task_id, attempt)` keys, invalid booleans, `completed=false` paired with `answer_correct=true`, or writing inside tracked directories fail immediately.
- The validator accepts zero sessions (`no_sessions`) and one session; five is the protocol target, not a technical minimum. Required metadata and columns must be present; blank outcome cells are permitted and remain unmeasured. Five formative sessions diagnose usability and comprehension issues only; do not generalize completion rates or accuracy to all shoppers.
