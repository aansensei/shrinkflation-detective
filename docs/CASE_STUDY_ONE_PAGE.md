# Shrinkflation Detective: one page

## Question

When a US branded food keeps its barcode, how often does its declared package
size shrink rather than grow, and how far can that answer be trusted?

## Data and method

USDA FoodData Central branded foods, release of October 29, 2026: 1,986,471 US
rows and 440,259 barcodes. Revisions of one barcode are compared, incompatible
units and reversions are removed, and changes of 2% to 25% are counted.
Intervals resample brand owners. 57% of rows have no package weight.

## Result

| Measure | Value |
| --- | --- |
| Size reductions and enlargements | 468 and 251 |
| Share of changes that are reductions | 65.09% (95% interval 58.91 to 71.48) |
| Median reduction | 9.2% |
| Event precision, unsure counted as wrong | 83.42% (95% interval 64.12 to 94.30) |
| Event precision, unsure counted as correct | 93.30% (95% interval 73.16 to 98.33) |

Precision comes from 180 of 719 events, drawn by stratum and graded by the
project owner.

## How far to trust it

* One owner graded every event. The second wave mostly worked from a grading
  sheet, with the source record opened for 13 of 120 events.
* Unsure verdicts were 20 of 60 in the first wave and 3 of 120 in the second.
  Eight events were graded again after the results were seen, and one changed.
* The rise between 2021 and 2022 to 2023 comes from one data provider and is
  not stable under two of the robustness checks. The overall majority is.
* The records hold no shelf prices or sales weights, so there is no inflation
  estimate and no claim about the whole market.
* A product that moves to a new barcode is not seen.

## Engineering

* A scheduled collector keeps a public price history, and the site deploys only
  after tests and browser checks pass on the same commit.
* A Kafka, Spark, PostgreSQL, Cassandra and Redis path passed replay, late event
  and batch equivalence checks on a disposable stack with fictional events.
  Behaviour under load is not measured.
* Price forecasting was tested for feasibility and refused: no series has a
  complete 45 day window, and the longest daily run is five days.

## Not established

Shopper benefit, product matching quality and forecast accuracy.

## Evidence

[Findings](PACKAGE_SIZE_FINDINGS.md), [error analysis](PRECISION_ERROR_ANALYSIS.md),
[streaming validation](STREAMING_VALIDATION.md),
[forecast feasibility](FORECAST_FEASIBILITY.md),
[long case study](CASE_STUDY.md) and the
[live site](https://aansensei.dev/shrinkflation-detective/).
