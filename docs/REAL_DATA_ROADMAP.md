# Real data implementation roadmap

## Product direction

Primary pages use recorded observations. A price comparison keeps barcode, store,
currency and reported price basis fixed, exposes dates and report identifiers,
and excludes ambiguous dates. Package shrinkage and forecasts require additional
evidence beyond an observed shelf-price difference.

Release b8bbbec connects the overview, price-change ledger, history inspector and
readiness page to the public export. Its CI and Pages workflows completed successfully.
The current correction restores the opening noodle story on Overview and adds the
draggable illustrated loupe shelf. The current shelf refinement selects six
source-reviewed historical shrink cases and is pending release.

## Phase status and remaining gates

| Roadmap area | Implemented behavior | Remaining work or evidence |
| --- | --- | --- |
| Licensed collection and bronze archive | Daily Open Prices exports, changed-record archive, retryable outbox and verified database delivery. State and analytical artifacts support recovery. | Observe continuing scheduled runs and storage use. Retention pruning remains governed by ADR 005. |
| Silver quality and unit normalization | Reject invalid, future and duplicate observations. Normalize only explicit kg, liter and item price bases. Preserve source availability clocks. | Independently dated package-size evidence remains unavailable for ordinary package-price histories. |
| Old and new price comparison | Same-barcode, same-store, same-currency, same-basis histories. Conflicting same-day prices are excluded. Identical reports collapse deterministically. | Full catalog access beyond bounded static publication requires an approved public API host and refresh guarantees. |
| Primary web routes | Overview, ledger, history and readiness use real export data. Inspector exposes chosen dates, point-only chart, source IDs, promotion reports and an explicit annual spending scenario. EN and VI share the same dataset. | Publish and verify the current source. Direct mobile and keyboard checks remain release observations, not assertions from typechecking. |
| Opening story and detective shelf | The noodle story and timeline stay on Overview. The glass loupe scans six source-reviewed historical reductions in g, ml and item counts. Ounce handling remains covered by regression tests. Original SVG drawings reveal quantity loss and link evidence. Every featured case has a source price pair and quantity pair. Cards display price, quantity and normalized unit price; the panel separates all three percentage changes. See VERIFIED_SHRINK_CASES.md. These cases are separate from collected Open Prices histories. | Publish the restoration and verify pointer, keyboard and mobile interactions. No remote image request is needed for the shelf. |
| Package size and SCD2 | Versioned-size interfaces, unit rules and baseline detector exist. Original labels such as oz, fl oz, g, ml and counts remain available. Regression tests cover unchanged shelf price with 10 oz reduced to 8.5 oz and a 17.65 percent unit-cost increase. | Connect independently dated real quantities before flagging shrinkage or computing a real SFI. Current metadata cannot establish old package contents. |
| Temporal features and baseline evaluation | Feature, feasibility, purge and baseline implementations have tests. The export publishes real feasibility counts. | Current normalized-price model gate is NO GO. Obtain sufficient observed daily windows and establish historical revision availability. Do not fill gaps merely to pass screening. |
| Quantile LightGBM | Native synthetic execution has been measured. It remains research evidence rather than a production recommendation. | Train and evaluate on eligible real histories, with calibration and holdout separation, then beat the stronger baseline. |
| CQR and TreeSHAP | Calibration and explanation code and typed artifact contracts exist. | Produce valid real-data intervals and explanations for a model that passes the prior gates. No invented Buy/Wait, P10/P50/P90 or attribution values appear on the real routes. |
| Streaming infrastructure | Kafka, Spark, Cassandra and Redis implementations and operational contracts remain available. | Verify the actual live stack separately. Static publication currently uses the licensed bulk collection archive. |
| MLOps monitoring | Typed expiry, Wilson coverage and drift contracts distinguish missing evidence from zero. | Real coverage and drift measurements require an approved deployed real-data model and observed outcomes. |
| Personal price book | A tested foundation is preserved in an ignored checkpoint after the owner prioritized real public histories. | Complete the browser-local form, storage/privacy copy, import/export and mobile flow after the real history release. User entries remain separate from verified public and training data. |

## Publication acceptance

The public JSON contains the existing bounded observation browser, a country-balanced
selection of at most 200 comparable histories, up to 20 histories per country and
up to 60 dates per history. Caps and excluded conflicts are visible. Longer series
retain their first and newest points. No missing date is interpolated.

The publisher must include nonempty observations and comparable histories, exact
exported JSON bytes and every real EN/VI route. Automated checks cover grouping,
conflicts, evidence identity, limits, arithmetic, schema validation and route
presence. The examples section retains fictional illustrations with persistent
sample labels. These are not used as missing real-data fallbacks.

Follow [the product plan](PRODUCT_PLAN.md), [forecast feasibility](FORECAST_FEASIBILITY.md)
and [collection operations](OPEN_DATA_COLLECTION.md) when completing the remaining
phases. A working synthetic component is not marked as connected to real data until
that connection and its required evidence are verified.
