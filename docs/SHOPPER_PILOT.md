# Shopping usability pilot

This is an executable formative protocol, not a completed user study. Begin with
five sessions to find concrete comprehension and interaction problems. That
proposed count does not establish population performance or statistical power.
Use the existing EN/VI shopping workspace on mobile and desktop.

Use the [bilingual facilitator sheet](SHOPPER_FACILITATOR.md) for consent, exact prompts and recording.

## Fixed task inputs and answers

All inputs below are **Sample data** invented for this pilot, not retailer prices.
Keep this notice visible in the task sheet throughout each session. Offer A and
Offer B are identifiers, not brands. Use one currency and grams or milliliters;
do not add currency conversion, store-trip costs, promotions or mixed variants.

| Task | Inputs given to the participant | Question | Answer key, hidden during the task |
| --- | --- | --- | --- |
| T1, unit comparison | A costs USD 3.00 for 250 g. B costs USD 4.40 for 400 g. They have comparable contents | Which has the lower unit cost and what does 400 g cost under each unit price? | A is USD 1.20 per 100 g; B is USD 1.10. B is cheaper. At 400 g, USD 4.80 versus USD 4.40, a USD 0.40 difference |
| T2, fixed basket | First observation December 5, 2026; second December 12. Item A is 500 g for USD 4.00, then 400 g for USD 4.00. Item B is 1 L for USD 3.00, then 1 L for USD 3.60. Fixed basket demand is 1000 g of A and 2000 ml of B | What is the cost change for unchanged contents, and which item changed size? | A costs USD 8.00 then USD 10.00 for 1000 g. B costs USD 6.00 then USD 7.20 for 2000 ml. Total USD 14.00 then USD 17.20, up USD 3.20 (22.86%). A's package price is unchanged but its unit cost rises 25% |
| T3, whole-package checkout | Need at least 1000 g. A costs USD 2.10 per 300 g package. B costs USD 3.80 per 500 g package. Both are available at one store | What whole-package purchase gives the lowest cash bill? | Two B packages cost USD 7.60 for exactly 1000 g. Four A packages cost USD 8.40 for 1200 g. Two A plus one B cost USD 8.00 for 1100 g. A's cheaper unit price does not give the cheapest bill for this demand |

For T2, explain in the answer key that the fixed-quantity basket allows fractional
package equivalents for accounting. T3 requires buying whole packages. Neither
task proves a retailer's real historical shrinkage, because the prices and sizes
are fictional inputs. A task should also ask participants to explain that real
public-history coverage can omit items and does not guarantee current shelf prices.

## Session procedure

1. Give the participant the sample-data notice, task inputs and workspace, with
   the answer key hidden. Record a session alias, language, viewport and source
   commit. Never use a person's name as the session identifier.
2. Start timing when the participant begins a task. Record active seconds,
   completion and the participant's answer. Pause timing during unrelated breaks.
3. Record whether help was required and the reason. An assisted completion is
   recorded separately from an unassisted completion. Do not supply the correct
   answer while collecting an unassisted attempt.
4. Ask the participant to explain package price versus unit cost, fixed contents
   versus a whole-package bill, and the meaning of missing history coverage.
   Record uncertainty and wrong explanations without correcting the stored result.
5. Reveal the answer key after the attempt, record the concrete point of confusion
   and repeat only as a separately identified retry. Do not replace the first result.

## Recording and next decision

Use one private row per task attempt with these columns:

```csv
session_id,task_id,attempt,locale,viewport,source_commit,completed,answer_correct,help_required,active_seconds,coverage_limit_understood,notes
```

Blank outcomes mean not measured. Do not fill them with zeroes or model judgments.
After the first sessions, validate and summarize the private CSV offline without
publishing participant files or notes:

```powershell
python -m services.automation.shopper_pilot --csv ..\private-evidence\shopper_pilot_sessions.csv --output ..\private-evidence\shopper_pilot_summary.json
```

The CLI rejects duplicate `(session_id, task_id, attempt)` rows, invalid flags
and public output paths, keeps blank fields as `None`, separates first attempts,
retries and assisted completions, reports explicit denominators, and leaves rates
unset when a denominator is zero. Describe this small formative sample without
generalizing its success rate to shoppers. Prioritize observed wrong cost
decisions and misunderstood coverage, then rerun the affected tasks after a
focused UI correction.
