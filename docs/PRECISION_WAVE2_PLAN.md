# Second precision wave plan (2026-12-19)

## Design and verification

The first frozen sample covers 60 of 719 retained events in ten populated strata defined by calendar period, the top five categories versus other categories, and direction. The generator sorts events by ID inside each stratum, shuffles using seed 42, takes one event per stratum, then fills successive rounds across the strata with the lowest sampled population fraction ordered first. This allocation depends on population sizes, not grading. Conditional on the stratum sample sizes, the shuffled prefix is a simple random sample without replacement.

The local primary event SQLite population is read in insertion order. The full wave 1 generator reproduces the frozen manifest exactly, including its population fingerprint, stratum populations and all 60 immutable rows. The local USDA archive SHA-256 also matches the study provenance. No private grading sheet is needed to draw wave 2.

Allocate additional slots one at a time to the stratum with the lowest current sampled fraction among nonexhausted strata, using the stratum label to break ties. Within each stratum draw uniformly without replacement from the remaining IDs using a separate fixed seed, 20261219. The union is a simple random sample without replacement within each stratum: for any union of the specified size, every possible first wave subset of that union has equal probability, and its complement is selected uniformly from the remaining population. The stratum totals depend only on the frozen populations and sample counts. Neither allocation nor seed is tuned using verdicts.

## Widths under assumed precision

Each column assumes the same precision in every stratum and uses the nearest integer success count, rounding halves up, for the planned sample size. These are planning assumptions, not results, estimates of future grading, or guaranteed intervals. The published method inverts exact hypergeometric tails with tail probability 0.05 divided by twice the number of populated strata. Sum the integer lower and upper population success limits and divide by the total population for the simultaneous conservative 95% interval. The table reports the width in percentage points.

| Combined sample | Extra human grades | Assumed 75% | Assumed 85% | Assumed 95% |
| :--- | ---: | ---: | ---: | ---: |
| 120 | 60 | 45.90 | 41.03 | 30.74 |
| 180 | 120 | 36.16 | 31.99 | 23.09 |
| 240 | 180 | 30.46 | 26.15 | 18.78 |

Recommend **180 combined events**, requiring 120 additional human grades. This prioritizes a material reduction in width over the 120 event plan while avoiding another 60 grades for the smaller marginal improvement from 180 to 240. No individual verdict was considered. The choice occurs after publication of wave 1 and is not a prospective protocol for the original study.

| Stratum | Population | Wave 1 | Wave 2 | Combined |
| :--- | ---: | ---: | ---: | ---: |
| 2021 or earlier, other, enlargement | 21 | 6 | 0 | 6 |
| 2021 or earlier, other, reduction | 22 | 6 | 0 | 6 |
| 2021 or earlier, top five, enlargement | 5 | 5 | 0 | 5 |
| 2021 or earlier, top five, reduction | 6 | 6 | 0 | 6 |
| 2022 to 2023, other, enlargement | 162 | 6 | 32 | 38 |
| 2022 to 2023, other, reduction | 287 | 7 | 59 | 66 |
| 2022 to 2023, top five, enlargement | 34 | 6 | 2 | 8 |
| 2022 to 2023, top five, reduction | 137 | 6 | 26 | 32 |
| 2024 onward, other, enlargement | 29 | 6 | 1 | 7 |
| 2024 onward, other, reduction | 16 | 6 | 0 | 6 |
| Total | 719 | 60 | 120 | 180 |

A direct stratified finite population interval for the weighted estimator may be less conservative than summing simultaneous per stratum bounds. Its finite sample coverage would need independent verification, especially with sparse strata. Adopting an alternative after observing wave 1 would be a post hoc method choice and must be disclosed. The existing interval method remains unchanged for both scenarios.

## Freeze and score

Generate the immutable second manifest before grading. The command refuses to overwrite files and rejects a sheet path within a repository.

```powershell
python -m services.package_sizes.precision_wave2 generate --sqlite data/package_sizes/fdc_package_sizes.sqlite3 --sheet C:\workspace\fdc_wave2_blank.csv
```

After the owner grades the additional rows, score the two complete sheets against their manifests.

```powershell
python -m services.package_sizes.precision_wave2 score --wave1-sheet C:\private\wave1.csv --wave2-sheet C:\private\wave2.csv
```

The combined score is private and is not a publication command. The first wave artifact remains unchanged. A later grading pass over named second wave events is passed with `--wave2-regrade`, and its size and changed verdict count are published. Publication goes through a separate release gate that replays the score from both sheets, binds both manifest hashes and writes only aggregates to `apps/web/public/data/package-size-precision-combined.json` and the README precision sentences.

```powershell
python -m services.package_sizes.publish_precision_combined --wave1-sheet C:\private\wave1.csv --wave2-sheet C:\private\wave2.csv --score C:\private\combined_score.json --records-opened 13 --wave2-regrade C:\private\regrade.csv
```
