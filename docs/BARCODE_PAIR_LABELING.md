# Blind barcode pair labeling

Use the blank CSV exported by the frozen sampling command. Do not consult the
manifest or scoring outputs while labeling. Inspect the two descriptions,
declared quantities, dates and original FoodData Central records linked in each
row. Preserve every immutable field and pair ID.

Use exactly one of these labels:

* `same_product`: the same item in another size, supported by its description,
  variant, formulation and package evidence. This does not establish that the
  older barcode was withdrawn or that the two sizes were sold successively.
* `different_product`: the records describe different items, variants or
  incompatible pack configurations.
* `unsure`: the evidence is inadequate or contradictory. Do not force a choice.

Three fictional examples, not evidence from the sample:

| Older item | Later item | Illustrative label |
| --- | --- | --- |
| Fictional Willow plain oat snack, 100 g | Fictional Willow plain oat snack, 90 g, otherwise identical documented item | same_product |
| Fictional Willow vanilla yogurt, 200 g | Fictional Willow strawberry yogurt, 180 g | different_product |
| Fictional Willow assorted bites, 100 g | Fictional Willow bites, 90 g, no variant information | unsure |

Optional notes can record the human reasoning, but never change immutable
columns. Return both the complete sheet and its original frozen manifest to the
local evaluator. Candidate ranking is not a measure of market shrinkage,
barcode withdrawal or store shelf timing. No individual human label is public.
