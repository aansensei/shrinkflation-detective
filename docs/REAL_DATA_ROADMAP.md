# Real data and decision roadmap

## Product question and complete workflow

Help a shopper answer: has a comparable product become more expensive for the
same contents, how much does this change the cost of my chosen basket, and which
supported purchase alternative should I inspect?

The product workflow is:

1. Explain the problem with the noodle story and the illustrated detective shelf.
2. Collect licensed observations with source, store, currency and availability clocks.
3. Use a learned matching model to rank potentially comparable product versions.
4. Review identity and dated quantity evidence before approving a version relationship.
5. Calculate verified unit-cost changes and a constant-quantity basket scenario.
6. Compare supported package offers; add forecast-based guidance only after its own gates pass.
7. Measure errors, review effort and whether users make better supported decisions.

ML is part of discovering and prioritizing evidence. A model score is not a source
for a missing historical quantity or proof that one package replaced another.
The same-family relationship, coexistence of sizes, and an evidenced successor
relationship must remain distinct.

## Current foundation and status

Main commit `dc25942` (December 13, 2026 UTC) passed CI (`49162070762`) and
Browser Acceptance (`49162070670`). The newest verified live Pages deployment
remains `3ad4ea7` (publication `49085779530`, Live Website Health `49085974006`, 4
browser contexts) because `79b6da1` failed CI (`49161597227`) and `dc25942` changed
only `e2e/test_browser_acceptance.py` outside the publication path filter.
Newest scheduled collection `49068030030` and ML Readiness Assessment `49068114112`
succeeded on `81e3df9`, and Candidate Training Verification passed on `b201ef1`
(`49068748817`). The `apps/web/src/hooks/useCountUp.ts` hook remains unused on
Overview because Overview (`OverviewPage.tsx`) holds no factual summary statistic
cards separate from the interactive noodle price story, step indices, and
product case prices or package sizes.

| Area | Existing evidence | Work still required |
| --- | --- | --- |
| Licensed batch collection | Open Prices archive, SQLite recovery state, retryable Neon outbox, bounded public export and CI/publication gates | Continue source-availability capture and publish actual coverage/freshness |
| Source-reviewed shrink cases | Six canonical historical cases, Python/TypeScript validation, raw units, prices, distinct SVGs and source checks | Acquire confirmed identities, store scope and dated package evidence for more real cases |
| History matching boundary | Scope, currency, date, price and conflict checks; no invented quantities | The current six cases have zero eligible joins to ordinary public histories |
| Personal Price Book and decisions | Local schema v1, purchase history, explicit-period basket accounting, matched-item coverage and whole-package checkout optimizer | Measure shopper comprehension and task completion with human users |
| Browser and release integrity | EN/VI, native touch and geometry checks, byte verification, source/evidence manifests, same-source CI deploy gate, readiness loading fix, post-deploy live health checks (`49085974006`), Linux candidate training check (`49068748817`), and automatic readiness monitoring (`49068114112`) | Verify the first `43 15 * * *` UTC scheduled live health cron tick and publish `dc25942` / `79b6da1` frontend polish to Pages |
| Forecasting research | Quantile LightGBM, CQR, TreeSHAP and synthetic evaluation | Real forecasting remains gated. The local audit has 0 complete normalized 45-day windows and 0 130-day runs, on a snapshot with prices only through December 2. These are not claimed as latest production counts |
| Streaming and API modules | Kafka/Spark/SCD2/Cassandra/Redis/API implementations and contracts | Demonstrate a real operational workflow with replay, late events, query needs and measured cost |
| US package-size study | 719 primary changes, reconciled parser rules, post hoc robustness checks and a stratum-weighted precision scorer | Original 60-event grading sheet has `precision_status: unmeasured_pending_owner_review` and 60 blank verdicts. Do not infer event precision from parser agreement |

## Workstreams and acceptance

The targets below are proposed acceptance criteria, not measured achievements.
Implement one bounded cohort first. Select it using observed source coverage;
Madison coverage must be measured rather than inferred from global or UK data.

### M1. Evidence dataset and evaluation protocol

Build the missing real labeled dataset before choosing a sophisticated model.
Use licensed public product facts and reviewed source pairs, separate from private
price books and synthetic fixtures. Keep stable product/source IDs, original units,
market, variant, store scope, capture times, label provenance and disagreements.

Labels distinguish comparable variant, different variant, coexisting package sizes,
source-confirmed succession, and insufficient evidence. Include difficult negatives:
same brand but different flavor, concentration, market, multipack or product type.
A name similarity score, review decision or later catalog size cannot establish an
old quantity or a transition date.

Deliver a versioned annotation set, labeling guide and frozen evaluation split.
A pilot annotation budget of 150 to 300 unique pairs is a starting experiment,
not evidence of sufficient statistical power. Expand when held-out families,
positive examples or negative subgroups are too small to assess safely.
Independently recheck a sample and retain unresolved cases outside the truth set.

Acceptance: labels and evidence are reproducible; duplicate/reversed pairs and
shared product families cannot leak across splits; realistic negatives and a
sample outside the candidate generator are present. Six curated cases alone do
not constitute a training or performance benchmark.

### M2. Product intelligence as the first learned model

First decision: which possible product-version pair should a reviewer inspect?
Second decision: is there enough independently sourced evidence to approve a link?
The model supports the first; the reviewed evidence determines the second.

Start with a reproducible brand/market/category blocking and token-similarity
baseline. Reuse applicable normalization and MinHash/LSH code through explicit
real-data adapters. Benchmark blocking recall separately from scoring accuracy.
Train a regularized pair classifier on real labels; compare a small tree model
only if it improves the held-out result. Compare learned/frozen embedding retrieval
only as a challenger when the simpler baseline misses meaningful candidates.
Do not add multiple model families without an evaluation reason.

Use brand, variant, category, ingredient/formulation compatibility, market and
package descriptors with missingness indicators. Preserve both GTINs. Avoid
all-pairs scans, name-only joins and automatic connected-component merging.
An approved edge does not make every transitive pair a confirmed replacement.

Acceptance scorecard:

| Measure | Required comparison or gate |
| --- | --- |
| Candidate retrieval | Recall on independently labeled links, candidate count and runtime; inspect links missed by blocking |
| Pair scoring | Precision-recall curve, average precision, Precision@K and errors by market/variant; accuracy alone is insufficient |
| High-priority review queue | Proposed target: at least 95 percent held-out precision and a group-aware lower confidence bound of at least 90 percent; require useful yield versus the baseline and freeze threshold before the final test |
| Probability display | Reliability diagram plus Brier/log loss on separate calibration/test data; an uncalibrated score is not a probability |
| Useful work | More correct reviewed links at the same reviewer-time budget than rules/search alone; measure time including evidence checks |
| Safety and abstention | Reject or request review for unsupported markets, ambiguous variants and weak evidence; never fabricate an approval |

Keep tuning, calibration and final test families disjoint. A prospective later
cohort must test performance under new captures; a cross-sectional test does not
prove historical point-in-time availability. Report group-aware uncertainty and
how labels were sampled. Enriched hard-negative samples alone cannot establish
precision at the natural deployment prevalence. Correct uncertain labels before
using them for retraining; retain a random audit sample alongside active learning.

Release first in shadow mode, then as a reviewer queue after gates pass. Only the bounded `US:en:beverages` shadow pilot (`services/ml/matching/`) exists today; production deployment and multi-cohort approval remain gated.

### M3. Economics and a decision people can use

Build a constant-quantity basket using approved comparable items or explicit
user-entered facts. Keep two periods, currency, store scope, raw quantities,
package composition and item coverage visible. See PRODUCT_PLAN.md for the
accounting contract. This work can proceed alongside M1 using the existing
price book; it does not require waiting for the learned matcher.

Show the cost of buying the same contents, absolute and percentage changes, and
which items contribute most. Decompose shelf-price and package-size contributions
with a symmetric two-factor Shapley accounting identity. This is distinct from
TreeSHAP prediction explanations and establishes no causal macroeconomic effect.

Next, compare actual available package offers. An optional integer optimization
module can minimize checkout cost subject to whole packages, required amounts,
budget, maximum store count and user-approved substitutions. Include leftovers
and travel assumptions. A constant-quantity fractional cost is not a feasible
checkout total; do not claim current availability from an old observation.

Acceptance: independent Decimal/golden checks, additive contribution totals,
explicit weights, missing-item coverage, no currency mixing, no invented dates,
and EN/VI mobile usability. Validate any optimizer against exhaustive small cases,
infeasible cases and a simple purchase heuristic. Measure whether pilot users can
identify the cheaper comparable option and understand why the basket changed.

### M4. Statistical investigation and real forecasting

Add change-point or anomaly research only for eligible observed series. Benchmark
a robust/rule baseline first, then a selected statistical method. Evaluate price
breaks separately from package changes and promotions. Preserve irregular time
gaps; dense-calendar assumptions need an appropriate dataset. Use reviewed events
and fixed alert budgets to measure false alerts, missed events and detection delay.
An anomaly is a request for investigation, not proof of shrinkage or deception.

Keep the original 14-day normalized-price LightGBM/CQR/TreeSHAP workstream. Its
existing readiness gate is unchanged: historical quantities, source availability,
complete feature/target windows and independent temporal evaluation are still
required. Do not forward-fill data or relabel package prices as unit prices to
make training possible. A different sparse-event or shelf-price research target
needs a separate contract, baseline and evaluation; it is not this model's GO.

When eligible, compare last-value and justified seasonal baselines under purged
expanding windows, separate tuning/calibration/final holdout and point-in-time
features. Report pinball loss, normalized error, interval coverage and width by
cohort, plus decision cost including stockout/delay assumptions. Promote only if
predictive and decision performance justify complexity. CQR guarantees must not
be assumed to survive temporal dependence or shift; monitor observed coverage.
TreeSHAP describes model contributions, not causes of retailer behavior.

Retain Macro Bridge with point-in-time CPI/PPI vintages, release lags and matching
geographic scope. Compare price-history-only and justified macro/package-feature
ablations on the same held-out origins. Missing or late macro inputs must not
become invented zero values; US indicators do not establish a global cost driver.

### M5. Serving, streaming and MLOps tied to the workflow

Initially publish bounded, versioned batch model/queue artifacts through the
existing static release path. Record model/data/label versions, thresholds,
evaluation cohort, expiry, uncertainty, provenance and code SHA. Invalid, expired
or out-of-scope artifacts retain the factual tools and show an unavailable state.
Each task needs its own model card and release gate.

Preserve the full Kafka/Spark/Postgres SCD2/Cassandra/Redis/FastAPI roadmap.
Demonstrate it in an isolated stack using a scoped real event replay before making
it a serving dependency. Define the role of each store and measure replay
correctness, deduplication, late-event handling, backlog, query latency and resource
cost against batch. The legacy USD event contract must not silently ingest
multicurrency Open Prices events; an explicit versioned adapter is required.
A public API, continuous serving or new infrastructure requires a justified query
need, access/cost decision and operational owner.

Monitor source freshness, cohort coverage, rejected units, matching precision on
newly reviewed samples, reviewer disagreement, queue age and supported-market
coverage. Add forecast coverage/Wilson diagnostics, interval width and drift only
when forecast outcomes exist. Demonstrate rollback and replay. A feature-drift
alert alone does not prove model quality changed or authorize automatic retraining.

## Delivery order and user pilot

1. Give Overview, shopping tools, public history and method/readiness distinct
   roles. Keep legacy URLs functional and preserve the story/loupe. Separate the
   production path from research modules in documentation and secondary navigation.
2. Deliver M1 labels and a candidate baseline in parallel with M3 basket accounting.
3. Evaluate M2 on held-out real families, then integrate a bounded review queue
   and explicitly approved links with the existing evidence validator.
4. Run a small pilot: measure review effort and matching errors for the operator,
   and task completion/comprehension/return use for shoppers. Compare against the
   present search/comparison workflow. Do not infer willingness to pay from visits.
5. Continue M4 and M5 as their task-specific gates open. Report failures and retain
   the simpler baseline when it works better. The remaining roadmap is preserved.

## Separate gates and sources

The current readiness CLI assesses the dense normalized-price forecast only.
M1/M2 linkage needs labeled identity evidence, M3 needs a specified basket, and
M4 statistical detection needs appropriate observed sequences. One NO GO does not
ban every ML task, and a passing linkage model cannot unlock price forecasting.
Private price-book entries stay outside public training by default. Synthetic
fixtures remain tests rather than real-world performance evidence.

Method references, not implementation or adoption claims:
* [Link evaluation and clerical review](https://moj-analytical-services.github.io/splink/topic_guides/evaluation/edge_overview.html).
* [Probability calibration](https://scikit-learn.org/stable/modules/calibration.html).
* [Conformalized Quantile Regression](https://proceedings.neurips.cc/paper/2019/hash/5103c3584b063c431bd1268e9b5e76fb-Abstract.html).

Existing publication caps, byte/provenance checks, language parity, browser gates,
licensed-source rules and safeguards remain required. No new forecast model,
infrastructure or remote release is completed by this document.

## Implemented decision and M1/M2 batch status (December 6, 2026 UTC)

1. Navigation gives Overview, Shop, History, Method and About separate roles.
   Legacy routes, bilingual story, illustrations and loupe remain available.
2. M3 constant-quantity accounting is implemented with exact additive price/size
   contributions, explicit windows, exclusions and reference-expenditure coverage.
   Suggested weights are disclosed as a one-offer scenario, distinct from explicit
   user weights. maxGapDays bounds the interval between observations, not age
   relative to a window end. Separate freshness limits (`maxAgeDays`) and bounded
   exact integer whole-package checkout planning (`apps/web/src/lib/checkoutOptimizer.ts`,
   `CheckoutPlanner.tsx`, verified against an exhaustive oracle over bounded small
   instances) are now implemented under `/shop` and `/vi/shop`, keeping cash bills,
   subjective store trip costs, and fractional B1 comparisons distinct.
3. M1/M2 is an inspected offline pilot: 1,595 named/branded US beverage products,
   341 families, 264 single-pass metadata labels, 235 resolved and 29 unknown.
   Family-disjoint pilot splits contain 117 train/tune, 51 calibration and 67 test
   pairs. HistGBDT pilot AP is 0.9690 versus baseline 0.8512. Empirical precision
   at the frozen raw-score threshold 0.70 is 19/19; its population lower bound is
   unavailable. All-success bootstrap resampling is not evidence of certainty.
   Platt diagnostics (Brier 0.0518, log loss 0.1769) are descriptive. Deployment
   calibration is unproven, so the queue exposes raw scores, not probabilities.
   Family-bootstrap estimates with observed errors are also descriptive of this
   selected pilot and do not establish deployment coverage.
4. Matching remains `shadow_only`. A pure-Python frozen logistic bundle
   (`services/ml/matching/model_bundle.py`, `frozen_scoring.py`,
   `pilot_logreg_bundle.v1.json`, inspected pilot test AP `0.9587` vs baseline
   `0.8512`; offline HistGBDT challenger AP `0.9690` preserved separately),
   immutable content-addressed cohort captures (`captures.py`), bounded
   queue generation (`queue_builder.py`), append-only review-event contract
   (`services/ml/matching/review_events.py`, `apps/web/src/lib/matchingReview.ts`),
   local operator workbench (`ReviewWorkbench.tsx` on `/macro-health`), and v2
   prospective evaluation manifest/runner (`services/ml/matching/prospective_eval.py`)
   are implemented and enforce strict exclusion of inspected pilot products and
   families, frozen-bundle byte bindings, and `quantity_evidence` gating for
   `confirmed_successor`. Prospective evaluation remains explicitly `blocked`
   pending post-cutoff independent second-human adjudication, representative blind
   blocking audit, and executed timed clerical review comparison. Tracked
   `apps/web/public/matching-queue.json` remains an explicit `unavailable`
   placeholder for default builds without capture inputs, while static publication
   stages and verifies a bounded 48-pair uncalibrated queue into
   `apps/web/out/matching-queue.json` with capture, bundle, and feature digests.
   A blinded equal-budget two-arm review study (`services/ml/matching/review_study.py`,
   `services/ml/matching/review_study_metrics.py`, `apps/web/src/lib/reviewStudy.ts`,
   `apps/web/src/components/matching/BlindReviewStudy.tsx`, and CLI subcommands
   `study-readiness`, `build-review-study`, `analyze-review-study`) now prepares
   paired-block connected-component randomized packs, requires verified
   `ProspectiveManifest` (`schema_version = 2`), non-null `cutoff_at`, and known
   post-cutoff `available_at` for prospective runs, enforces explicit outcome selection
   and fixed first-review order under `sd-matching-blind-study-v1`, separates
   `adjudicated_*` from `local_operator_*` outcomes and incremental effort timings,
   and runs paired-block cluster permutation analysis while keeping
   `promotion_gate_status = shadow_only` until independent human adjudications complete.
5. Offline replay and fault injection cover sink repair and identity conflicts.
   Exact replay is checked before current-package transitions. Live PostgreSQL
   locking and Kafka/Spark/Cassandra/Redis integration remain unverified.
6. The 14-day forecasting NO GO gate is unchanged. Macro Bridge ablations,
   change-point detection, live streaming integration and MLOps promotion each
   retain their own evidence gates and remain incomplete.

## Progress check on December 12, 2026

The factual shopping MVP and the same-barcode package-size study are published.
The original 60-event manual sheet remains ungraded. Matching has an inspected
pilot and review tooling, but no completed prospective independent adjudication
or measured human review-time advantage. It stays shadow_only. No production
forecast, buy/wait recommendation or automatic successor approval is authorized
by these results.

The local read-only readiness audit covers prices through December 2, 2026 and
one source-availability day. It reports 331,935 eligible rows and 261,540 series,
but no complete normalized 45-day windows or 130-day screening runs. The latest
production collection succeeded on December 12; the older local audit is not a
measurement of that newer archive. The readiness page's unconditional fetch skip
is corrected in source cb04b9f so its published snapshot metrics can load.

Live streaming integration remains unverified. Docker is not available in the
current execution environment, so no live Kafka/Postgres/Cassandra/Redis result
is claimed. Do not replace missing human labels, time coverage or live-system
verification with synthetic metrics.

Next human-dependent work: grade the package-size sample; run the blinded
matching review with independent adjudication and timing; conduct the shopper
pilot. Continue collection while the required observed temporal coverage grows.
The source-CI deployment gate and readiness fix were released in cb04b9f.

## Next delivery batch

Source `81e3df9` completed collection (`49063563039`), CI (`49063564203`),
ML Readiness Assessment (`49063692146`), Pages publication (`49063692157`),
Live Website Health (`49063892028`) and Browser Acceptance (`49063564184`).
Run `49063692146` confirmed automatic `workflow_run` trigger binding to
`49063563039`, exact SHA-256 verification
(`7cd283cd3eeac89ca6f703adad119f79b11b17aedb61ceaa29d24d73a40ddec8`), a `NO GO`
forecast decision (359,172 input rows, 337,530 eligible barcode rows, 266,443
series, zero 45-day normalized windows, zero 130-day runs, 9 retained snapshot
dates), a `prepared` prospective matching study (`cap-20261213T035139Z-7cd283cd3eea`,
63 eligible components, 12 pairs per arm), and an `unchanged` candidate report
(`promotion_allowed: false`). The [next delivery steps](NEXT_STEPS.md) specify
acceptance for human grading, prospective matching, the
[shopper pilot](SHOPPER_PILOT.md), forecasting and live streaming. No human
pilot outcomes or model promotion are implied by the implementation.

Readiness reports additionally distinguish retained price-snapshot metadata from
the current-record snapshot pointers used for retirement detection. A projected
single availability date is not evidence of a single collection job. Neither
count verifies historical revisions. The [Ditto research note](MATCHING_RESEARCH.md)
records a possible matching challenger while retaining the current model and
independent evaluation gates.

Source 2134313 restores Overview as the home route in both languages, with
the owner's noodle story and sourced interactive shelf. The complete study
occupies a separate Findings route. Homepage acceptance now checks both story
and shelf directly, alongside mobile navigation and study-fragment forwarding.
The successful publication is verified through GitHub workflow metadata. Direct
live-page browser inspection was unavailable during this follow-up.

The time-boundary release in `c2c5e51` enforces prospective cutoffs, excludes
unknown or invalid availability and blocks inference for invalid pack or review
clocks. In the older local December 7 archive, zero products passed the cutoff,
whereas production run `49063692146` (`81e3df9`, capture
`cap-20261213T035139Z-7cd283cd3eea`) prepared a 24-pair prospective pack across
63 eligible components. Human review sessions and independent adjudications are
still required; the cutoff and frozen model remain unchanged.

The follow-up EN/VI web audit repaired Overview/Macro metadata, navigation links
to History and Macro Health, mobile `BottomSheet` and inline `SampleBanner`
/ `contents-pill` placement, 44 px touch targets on `Findings` and mobile nav,
Vietnamese basket date formatting, immediate clearing of stale checkout results
when demand items are removed, `author-avatar.jpg` compression (65 KB vs 2.47 MB)
and shared in-memory caching for `/data/open-prices.json`, verified in live
headless Chromium across mobile and desktop viewports alongside scripted
execution of the three pilot tasks (which does not substitute for human pilot
sessions).

On the engineering and automation side after `dc25942`, all three human-evidence
pipelines now include non-destructive blank worksheet generators and validators
([human evidence runbook](HUMAN_EVIDENCE_RUNBOOK.md)), `captures.py`
resolves per-product snapshot download clocks directly from each row's own
`current_records.snapshot` while keeping hash-frozen `cohort.py` unchanged, `readiness.py` and `ml_readiness.yml` support run-to-run
delta comparisons without altering `NO GO` gates, `services/streaming/validate_stack.py`
and [isolated streaming validation](STREAMING_VALIDATION.md) separate deterministic
offline contract checks from partial service probes (no Kafka round trip, Spark job,
or Cassandra writes; live Docker remains unverified locally because `docker` is absent),
and `publish_web.yml`, `browser_acceptance.yml`, `web_publication.py`, plus
`workflow_gates.py` enforce passing CI and Browser Acceptance for the exact `main`
source SHA across all 24 EN/VI routes.
