# Shrinkflation Detective

Did the price change, or did the package? This project measures declared package
size changes in United States food records, compares real shelf prices per unit,
and states plainly what the evidence cannot yet support.

[Live site](https://aansensei.dev/shrinkflation-detective/) |
[Tiếng Việt](https://aansensei.dev/shrinkflation-detective/vi/) |
[One page summary](docs/CASE_STUDY_ONE_PAGE.md) |
[Case study](docs/CASE_STUDY.md) |
[Findings](docs/PACKAGE_SIZE_FINDINGS.md) |
[Method](docs/PACKAGE_SIZE_METHOD.md)

![Overview page with the illustrated noodle price story](docs/images/home.jpg)

## Results and limits

| Result | Meaning |
| --- | --- |
| 65.09 percent | Share of retained size changes that were reductions: 468 smaller, 251 larger |
| 9.20 percent | Median size cut among those reductions |
| NO GO | Forecast audit: the longest unbroken daily price series is 5 days, short of the 45 required |

The first two describe record revisions in one public dataset, not the whole
market. <!-- precision-summary -->Event precision from 180 frozen stratified events graded by the project owner in two waves is 83.42% (95% interval 64.12% to 94.30%) counting unsure as wrong, or 93.30% (95% interval 73.16% to 98.33%) counting unsure as correct, conditional on random sampling within strata. Unsure verdicts were 20 of 60 in the first wave and 3 of 120 in the second, where the grader opened the USDA record for 13 events. 8 second wave events were graded again after the results were seen, changing 1.<!-- /precision-summary -->

![Findings page with reduction and enlargement counts](docs/images/findings.jpg)

In USDA FoodData Central Branded Foods (release 2026-10-29, CC0), among records
whose declared net contents changed by 2 to 25 percent under the same barcode,
468 got smaller and 251 got larger: 65.09 percent reductions (brand clustered 95
percent interval 58.91 to 71.48), with a median cut of 9.20 percent. Changes are
rare, about 3 reductions per 1,000 record updates at the 2022 to 2023 peak.

Inside one data provider (Label Insight) the reduction share rose from 50.00
percent in 2021 to 69.55 percent in 2022 to 2023. The other provider does not
show the same pattern, so this is not a statement about the whole market. These
are record changes rather than shelf observations. Post hoc checks retain the
reduction majority, but the Label Insight increase has an interval containing zero
when the ten largest owners are removed or owners receive equal weight. <!-- precision-study -->Event precision from 180 frozen stratified events graded by the project owner in two waves is 83.42% (95% interval 64.12% to 94.30%) counting unsure as wrong, or 93.30% (95% interval 73.16% to 98.33%) counting unsure as correct, conditional on random sampling within strata. Unsure verdicts were 20 of 60 in the first wave and 3 of 120 in the second, where the grader opened the USDA record for 13 events. 8 second wave events were graded again after the results were seen, changing 1.<!-- /precision-study --> No price or inflation effect is computed.

The [method](docs/PACKAGE_SIZE_METHOD.md) explains the rules, source coverage,
suppression and robustness checks. The [second precision wave plan](docs/PRECISION_WAVE2_PLAN.md)
records the second wave design and the release gate for the combined result.

## What you can do on the site

The overview begins with a real observation from Ho Chi Minh City: crispy
stir-fried noodles went from 55,000 to 70,000 VND while the seafood portion
noticeably thinned. Explore the magnifying-glass shelf and Findings charts,
then use the bilingual shopping workspace to compare price per unit.

* Search a dated, bounded snapshot of real Open Prices observations and inspect their sources.
* Keep a personal price book, compare constant-quantity baskets, and plan whole-package purchases. Saved entries stay on your device.
* Read the observed history, study method and forecast readiness limits. Fictional examples stay labeled under `/examples`.

<img src="docs/images/phone-tools.jpg" alt="Price book and basket tools on a phone" width="300">

The Method page also carries an experiment on reductions hidden behind a new
barcode. A size rule proposes candidate pairs, and shared words, TF-IDF and
truncated SVD rank them. All three are checked against ingredient lists that the
rankers never read. TF-IDF, truncated SVD and ridge logistic gradient descent
are also implemented in NumPy and compared with scikit-learn
([math and code](docs/MATRIX_METHODS.md)). The project owner reviewed 150 frozen
pairs. In the top 35 of each ranking, 35 (shared words), 35 (TF-IDF) and 34
(truncated SVD) were judged the same product in a new size, against 0 of 103 pairs
drawn at random from the rest (4 unsure). The review and the rankings read the
same descriptions, and these counts are neither a market rate nor a recall estimate.

## How it is verified

* A second implementation, aligned to the primary rules after reconciliation, matches the same event set. That checks consistency, not correctness. The 180 event precision sample (60 in the first wave, 120 in the second) is graded by the project owner and scored against both immutable manifests.
* Python and web tests cover event parsing, interval scoring, shopping arithmetic, and the static publication contract. Browser acceptance exercises English and Vietnamese routes.
* Matching remains `shadow_only` pending independent prospective review. Forecasting remains NO GO. The manual streaming workflow passed ten stages on eight fictional observations on December 15, 2026, checking correctness. One [load run](docs/STREAMING_VALIDATION.md#december-22-2026-load-run) on December 22, 2026 stored 10,500 fictional events at 5 to 100 per second without reaching a breaking point.

Check the deployed code SHA in the
[release manifest](https://aansensei.dev/shrinkflation-detective/data/release-manifest.json)
and current workflow results on the [Actions tab](https://github.com/aansensei/shrinkflation-detective/actions).
See the [case study](docs/CASE_STUDY.md), [real-data roadmap](docs/REAL_DATA_ROADMAP.md)
and [next steps](docs/NEXT_STEPS.md) for detailed evidence and remaining work.

## Price history study

[Dominick's scanner data study](docs/DOMINICKS.md): lighter packages in cereals, cookies and frozen entrees from 1989 to 1997, and a two week price change model scored on weeks it never saw. Academic research data from the Kilts Center, not current prices.

## Run locally

Use Python 3.11 and Node from the repository root. Create and activate a virtual
environment, then install dependencies and run the web and API processes.

```powershell
python -m venv .venv
.venv/Scripts/Activate.ps1
python -m pip install -e ".[api,ingestion,dev]"
python -m pip install -r services/streaming/requirements-test.txt
npm ci
npm --prefix apps/web ci
npm run build
npm start
```

The web app listens on http://127.0.0.1:3000 and FastAPI on port 8000.
Use `npm run dev` for development. For the real-price snapshot, collection
prerequisites and optional services, follow [open data collection](docs/OPEN_DATA_COLLECTION.md)
and [operations](docs/OPERATIONS.md).

Run the checks:

```powershell
python -m compileall -q services tests
python -m ruff check services tests e2e scripts
python -m mypy services
python -m pytest -q
node scripts/check_no_emoji.mjs
node --experimental-strip-types --test tests/web_*.test.mjs
npm run typecheck
```

[Architecture](docs/ARCHITECTURE.md) |
[Model card](docs/MODEL_CARD.md) |
[Automation](docs/AUTOMATION.md) |
[Documentation index](docs/REAL_DATA_ROADMAP.md#documentation)
