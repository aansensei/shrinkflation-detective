# Shrinkflation Detective: one page

## Question

When a US branded food keeps its barcode, how often does its declared package
size shrink rather than grow, and how far can that answer be trusted?

## Data and method

USDA FoodData Central branded foods, release of October 29, 2026: 1,986,471 US
rows and 440,259 barcodes. Successive records of one barcode are compared. Pairs
with incompatible units and changes that later revert are removed, and changes
of 2% to 25% are counted, a rare event. 57% of rows have no package weight.

## Result

| Measure | Value |
| --- | --- |
| Size reductions and enlargements | 468 and 251 |
| Share of changes that are reductions | 65.09% (95% interval 58.91 to 71.48) |
| Median reduction | 9.2% |
| Event precision, unsure counted as wrong | 83.42% (95% interval 64.12 to 94.30) |
| Event precision, unsure counted as correct | 93.30% (95% interval 73.16 to 98.33) |

The share interval resamples brand owners. Precision estimates the share of real
changes from 180 of 719 events, drawn by stratum and graded by the project
owner. Both intervals cover sampling error only.

## How far to trust it

* One person graded every event, in two waves. The second mostly worked from a
  grading sheet, with the source record opened for 13 of 120 events.
* Unsure verdicts were 20 of 60 in the first wave and 3 of 120 in the second.
  Eight events were graded again after the results were seen, and one changed.
* The reduction share rose from 2021 to 2022 and 2023 within one data provider
  only. That rise is not stable under two of the post hoc robustness checks.
  The overall majority is stable under all of them.
* The records are voluntary submissions with no shelf prices or sales weights,
  so there is no inflation estimate and no claim about the whole market.
* A size cut that comes with a new barcode is not seen.

## Engineering

* Separately, a scheduled collector keeps a public shelf price history, and the
  site deploys only after tests and browser checks pass on the same commit.
* A Kafka, Spark, PostgreSQL, Cassandra and Redis path passed replay, late event
  and batch equivalence checks on a disposable stack with a few fictional
  events. Nothing published uses it.
* One load run sent 10,500 fictional events at 5 to 100 per second. All were
  stored, 95% within 6.6 seconds under a 5 second trigger. The breaking point
  was not reached.
* A feasibility audit ruled out price forecasting: no price series had a
  complete 45 day window, and the longest daily run was five days.

## Not established

Shopper benefit, product matching quality and forecast accuracy.

## Evidence

[Findings](PACKAGE_SIZE_FINDINGS.md), [error analysis](PRECISION_ERROR_ANALYSIS.md),
[streaming validation](STREAMING_VALIDATION.md), [forecast feasibility](FORECAST_FEASIBILITY.md),
[long case study](CASE_STUDY.md) and the [live site](https://aansensei.dev/shrinkflation-detective/).
