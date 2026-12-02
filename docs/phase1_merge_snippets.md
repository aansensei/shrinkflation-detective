# Phase 1 merge snippets

## docs/ASSUMPTIONS.md

Append this section. Existing assumptions are not replaced.

```markdown
## Phase 1 synthetic generation assumptions

1. Event rates are independent per-SKU probabilities over the configured horizon,
   not daily hazards. Each SKU receives at most one event of each kind. Events
   require an earlier observation; fake sales require three markup days and an
   earlier reference day. Short horizons can have no eligible event dates.
2. Honest promotion and fake-sale windows do not overlap for the same SKU.
   A fake-sale window takes scheduling precedence. Shrinks and macro activation
   can overlap either sale type. Every change in package size is an injected
   shrink. Counts remain integral and physical sizes use hundredths of a unit.
3. Seeded macro pressure is a plain array stored in the effective configuration.
   Each SKU has a seeded pass-through coefficient. A macro_shift event marks the
   first observable shelf-price response after activation. The response persists
   for the remaining horizon. No macro bridge is imported.
4. Background repricing noise and modeled holiday discounts are not injected
   events. The modeled holiday dates are January 1, July 4 and December 25.
   These are simulation choices, not retailer behavior claims.
5. Ground-truth magnitude is the observed fractional size reduction for a shrink,
   the advertised discount for a sale, and the rounded shelf-price effect against
   a same-day counterfactual for macro response. A zero rounded macro effect is
   not labeled; the first subsequent observable response receives the label.
6. The baseline diagnostic uses the available promotional price, otherwise the
   shelf price. A shrink coinciding with a discount can be missed because the
   existing detector rejects price falls greater than one percent. The plain
   benchmark disables promotions, fake sales and macro activation; it retains
   noise and the configured modeled holiday effect.
7. Synthetic event digests identify canonical JSON source payloads in the emitted
   source_payloads.jsonl. These payloads are simulation inputs, not retailer API
   responses or Neon bronze history. All generated outputs are marked synthetic.
8. All benchmark diagnostics are simulation-only and must be excluded from real
   retailer metrics, SFI, leaderboards, model-performance claims and forecasts.
   Null precision or recall means the respective denominator is zero.
9. The generator uses the standard library and the existing Pydantic dependency.
   No package pins, external-service claims or additional dependencies are added.
```
