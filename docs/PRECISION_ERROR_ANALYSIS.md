# Why graded events were not judged real

Of 180 graded package size events, 145 were judged real, 12 false and 23 unsure.
This note groups the 35 false and unsure verdicts by primary cause. It does not
change any verdict, the frozen samples or the extraction rules.

The verdicts and notes are the owner's. An AI assistant assigned one cause to
each row from those notes and the frozen record fields, and the owner has not yet
reviewed that assignment. Rows and notes stay private.

## Causes

| Primary cause | Meaning | False | Unsure | Total |
| --- | --- | --- | --- | --- |
| Record conflict | A record contradicts itself or carries an entry error, such as a title and a weight field that disagree | 3 | 9 | 12 |
| Rebrand continuity | Same barcode and similar food under a changed brand, so product continuity is uncertain | 0 | 10 | 10 |
| Different product or variant | The two records describe different foods, variants or forms | 5 | 3 | 8 |
| No content change | The declared figures differ through rounding, gross against net weight or case weight | 4 | 0 | 4 |
| Not recorded | The verdict carries no note | 0 | 1 | 1 |

No grading note attributes a false or unsure verdict to the parser misreading the
declared weight field. One unsure row turns on whether "oz" means weight or fluid
ounces, which the record does not settle.

## A limit of the second wave, and the regrade

The grading sheet carries one brand per event, taken from the newer record when
it has one. The first wave verdicts came from opening the source records, where a
brand change is visible. The second wave was mostly judged from the sheet and the
offline page, which did not show the older brand.

Eight second wave events judged real turned out to differ in brand owner or brand
name. The owner graded those eight again on a page showing both brands, after the
combined results had been seen. Seven stayed real and one became unsure.

Brand owner or brand name differs between the two records, ignoring case, spacing
and punctuation, under the final verdicts:

| Wave | Judged real | Judged false | Judged unsure |
| --- | --- | --- | --- |
| First (60 events) | 1 | 3 | 12 |
| Second (120 events) | 7 | 3 | 1 |

Precision with unsure counted as wrong moved from 84.02% to 83.42%. The figure
with unsure counted as correct did not change. The missing older brand therefore
explains very little of the gap in unsure verdicts between the waves (20 of 60
against 3 of 120). Whether the waves judged a rebrand by the same rule is not
established, because no rule was written down beforehand.

## What could reduce these errors

These are suggestions for a later study version. None is applied, because changing
rules after seeing verdicts would alter the frozen population.

* Flag events whose description states a size that disagrees with the weight field.
* Carry both brands into the grading sheet, and decide in writing beforehand how a
  rebrand is judged.
* Flag case packs, where the declared weight can change while the contents do not.

## Reproducing the counts

The cause file and both graded sheets are private.

```powershell
python -m services.package_sizes.precision_errors --wave1-sheet C:\private\wave1.csv --wave2-sheet C:\private\wave2_merged.csv --causes C:\private\causes.csv --zip data\fdc\FoodData_Central_branded_food_csv_2026-10-29.zip
```
