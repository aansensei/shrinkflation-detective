# Shrinkflation Detective Web Design System and Specification

## 1. Art Direction and Core Concept

One idea organizes the entire experience: **a jeweller's loupe for grocery prices**. On the surface, a supermarket shelf looks calm, familiar, and unchanged. Looking through a calibrated optical lens reveals the quiet edits underneath: the dashed ghost of the old package footprint, the vanished portion glowing coral, and the flat sticker price flipping into true unit cost.

The visual register is **a gem laboratory crossed with a fine editorial magazine**:
- **Light mode is the default**, grounded on cool archival lab paper (`#F7FCFA`) with crisp white specimen surfaces (`#FFFFFF`), pale aquamarine assay trays (`#EAF7F3`), deep botanical ink (`#0B1F1C`), and hairline rules (`1px solid rgba(10, 111, 99, 0.16)`).
- **Editorial story moments** (the opening noodle bowl, the lens shelf, the spot-the-shrink comparison) breathe with generous whitespace (`64px` to `96px` vertical rhythm, `640px` to `720px` reading columns) and `Fraunces` display serif typography.
- **Forensic inspection surfaces** (Wall of Shame, Case Files, Macro Health) shift to high-density analytical tables, calibrated ECharts plots, and `JetBrains Mono` tabular figures.
- **One color, one meaning**: Aquamarine (`#0A6F63` text / `#7FFFD4` lens and fills / `#38B2AC` secondary line) always signifies evidence, measurement, and interaction. Coral (`#B4232F` text / `#FF5A5F` fill) always signifies loss, vanished package volume, or unit-price inflation.

### Explicitly Banned Patterns

Never ship any of the following in `apps/web`:
- Centered hero banner with a generic CTA button and three icon feature cards.
- Purple or indigo gradients, background blobs, or decorative glassmorphism cards everywhere.
- Stock food or grocery photography, generic SVG illustrations, or emoji/unicode pictographs.
- Template SaaS dashboards, cards nested inside cards, heavy drop shadows (only the physical loupe lens rim and modal overlays cast subtle elevation).
- Marketing filler copy ("AI-powered", "unlock insights", "revolutionize").
- Decorative looping animations, bouncing badges, spinning icons, confetti, parallax stacks, cursor trails, scroll hijacking, or input-blocking overlays.

---

## 2. Existing Workspace Audit (Gaps to Fix in Implementation)

Inspection of `C:\Users\Thien An Nguyen\shrinkflation-web\apps\web` revealed the following baseline gaps that `foundation` and page workers must resolve:
1. **Dark-only tokens in `globals.css`**: Currently `:root` hardcodes `#070B0C` dark mode only, with no light theme, no `[data-theme]` switching, and no pre-paint theme resolution script in `layout.tsx`.
2. **Missing `Fraunces` font**: `layout.tsx` loads `Inter` and `JetBrains_Mono`, but lacks `Fraunces` for editorial story typography.
3. **Header logo contrast bug**: `Header.tsx` currently hardcodes `/brand/lockup-horizontal-dark.svg` (whose strokes are `#F0FDF9`) and `/brand/symbol-32.svg` (which has a `#070B0C` square tile). On the new light default `#F7FCFA`, `lockup-horizontal-dark.svg` would be nearly invisible. The header must render `/brand/lockup-horizontal-light.svg` in light mode and `/brand/lockup-horizontal-dark.svg` in dark mode, with matching light/dark favicon/manifest checks (`icon.svg` already supports `prefers-color-scheme: light` with `#F0FDF9` bg and `#070B0C` strokes; `manifest.ts` must update `background_color` and `theme_color` to `#F7FCFA`, and `viewport.themeColor` should declare light `#F7FCFA` and dark `#070B0C`).
4. **Hardcoded dark colors in `EChartBox.tsx`, `ProductInspectorView.tsx`, and `MacroHealthView.tsx`**: Tooltip backgrounds (`#070B0C`), axis labels (`#8CA39E`), and series colors (`#F0FDF9`, `#7FFFD4`) are hardcoded for dark mode and fail contrast on light `#FFFFFF` surfaces. All charts must read resolved theme tokens dynamically.
5. **Missing routes and footer**: `/play` and `/about` do not exist yet, `/` currently renders `WallOfShameTable` directly instead of the Story + Lens Shelf entry, `/wall` does not exist yet, and no site-wide `Footer` exists.

---

## 3. Web Research Log and Competitive Evidence

Before finalizing interactive concepts, web searches were conducted on December 3, 2026 across shrinkflation trackers, unit-price tools, consumer watchdogs, and data-journalism outlets. Any pattern that already exists as a generic standalone tool was dropped or redesigned so no false novelty claims are made.

### Sites and Tools Checked

| Source | Category | Observed Features | Design Decision for Shrinkflation Detective |
| --- | --- | --- | --- |
| `shrinkwatch.app` | Crowdsourced tracker | Barcode lookup, community sighting submissions, old vs. new unit-price math | Dropped generic user-submission forms and barcode-lookup clone. |
| `shrinkradar.com` | Global archive & index | Searchable brand/category index, repeat-offender tags, ShrinkRadar Index, unit calculator | Kept a fast sortable table on `/wall` only as a high-density evidence ledger, upgraded with proportional lost-portion silhouettes in every row. |
| `shrinkspotter.com` | Photo evidence log | User-uploaded package photos + form calculator for old/new unit price | Dropped photo-upload workflow and generic 2-input calculator form. |
| `mouseprint.org` | Consumer watchdog blog | Long-running editorial archive (Edgar Dworsky) with side-by-side product photos and fine-print callouts | Inspired editorial restraint and factual "Real observation" labeling; avoided blog-post article feed. |
| `unwraptruth.org` | Packaging transparency guide | Barcode app plus visual breakdown of 4 packaging tricks (concave bottoms, nitrogen slack-fill, narrowed depth, reduced sheet counts) | Dropped generic slack-fill explainer/cutaway diagram as a standalone novelty since UnwrapTruth already covers it. |
| `issueswith.com` | Web calculator | Form inputs for old/new weight and price returning unit-price inflation % | Dropped form-based old/new calculator. |
| `householdexpensetools.com` | Grocery calculators | Unit-price & bulk-buy calculators, simple air-gap comparison concept | Dropped standalone form calculators and generic linear air-gap bar slider. |
| `globalinflationcalculator.com` | Inflation benchmark tool | Year-over-year shrinkflation unit-price calculator compared against official CPI | Used CPI vs. Real Shelf comparison strictly on `/macro-health` tied to the Macro Bridge contract, not as a form calculator. |
| `exactfigure.com` & `mealthinker.com` | Unit price tools | Per-kg, per-liter, per-count grocery comparison widgets | Dropped bulk unit-converter widgets. |
| `trolley.co.uk` & `which.co.uk` | Supermarket trackers | UK supermarket price history and per-100g comparisons | Confirmed unit-price normalization (`$/oz`, `$/ml`, `$/count`) should sit directly beneath shelf tags. |
| `openfoodfacts.org` (Open Prices) | Open ODbL dataset | Crowdsourced receipt and shelf-tag prices under ODbL | Cited accurately in Data Sources and `/about` with explicit note that live Open Prices records are not shown in this fictional sample preview. |
| `washingtonpost.com`, `nytimes.com`, `bloomberg.com`, `pudding.cool` | Data journalism | Text/photo reporting on candy/grocery downsizing and broad macro graphics; searches surfaced no interactive scrollytelling site combining an optical loupe, conformal quantile forecasts, and TreeSHAP attribution | Confirmed our combination of an interactive loupe, tape-measure SCD2 dossier, conformal P10 to P90 forecast tide, and TreeSHAP balance scale is distinct within the searched set. |

---

## 4. The Six Core Experiences + Original Idea #7

### 1. Hook: The Bowl (`/`, top section)
- **Truth & Labeling**: Opens on the author's real observation in Ho Chi Minh City: a bowl of crispy stir-fried noodles went from `55,000 VND` (full of shrimp and squid) to `70,000 VND` (`+27%` price climb, with noticeably thinned seafood). Displays a clear pill badge: **`Real observation, illustrated`** (above or separate from the fictional-catalog note).
- **Strict Quantitative Rule**: State `+27%` for the price climb (`55,000` to `70,000 VND`). **Never state a percentage for the missing seafood**, because nobody weighed it. Describe the seafood change qualitatively ("Full of shrimp and squid" to "Noticeably thinner seafood").
- **Five-Second Headline**: Lands immediately in `Fraunces`: *"Same craving. 27% more money. Less in the bowl."*
- **Visual & Interaction**: Original crafted SVG or HTML5 Canvas overhead ceramic bowl illustration (no stock assets, no emoji). Crispy noodle nest, glossy sauce, distinct shrimp and squid pieces, and a tabular receipt/menu price tag (`55,000 VND` to `70,000 VND`).
  - Visitor drags a horizontal time scrub (or drags across the bowl timeline / clicks `"Earlier"` and `"Today"` preset buttons / toggles opt-in `"Play"`).
  - As time advances, the price steps from `55,000 VND` to `70,000 VND` (`+27%`), and individual shrimp and squid illustrations quietly fade out of the bowl.
  - Ends with one clear next step (`Inspect the grocery shelf` -> `#shelf`) and a `Skip to Wall of Shame` link.

### 2. The Lens Shelf (`/#shelf` on `/`)
- **Scene**: A two-row retail specimen shelf showing 6 fictional products from `FICTIONAL_PRODUCTS` (`Northvale Kettle Corn`, `Harborlight Whole Oat Beverage`, `Copperfield Bath Tissue`, `Briarwood Cold Brew`, `Sunridge Toothpaste`, `Cresthaven Greek Yogurt`). Without the lens, every package looks calm and normal, showing only brand mark, product name, and sticker price (`$4.99`, `$4.49`, etc.).
- **The Jeweller's Loupe**: A circular optical lens (`168px` to `200px` diameter on desktop, `144px` on mobile) with a `1.5px` `#7FFFD4` aquamarine rim, crisp dark-ink hairline bezel, subtle radial refraction/magnification (`transform: scale(1.06)` inside the clipped aperture plus subtle specular glass arc), and crosshair reticle ticks.
  - **Input parity**: Drag smoothly via mouse or touch (`PointerEvent` with `setPointerCapture` on the lens handle), move via `Arrow` keys when focused (`role="slider"` / roving lens target), or click a package directly to snap the loupe over it.
  - **Ordinary alternative**: A single toggle button `"Inspect all packages"` reveals all hidden overlays simultaneously without dragging, and specimen buttons jump the loupe directly.
  - **One-line prompt**: *"Drag the loupe over any package, or click a specimen, to see what changed inside."*
- **Under the Lens**:
  1. Dashed ghost perimeter of `old_size` (`10.0 oz`).
  2. Vanished portion (`-15.0%`) glowing in `#FF5A5F` coral hatch/fill.
  3. Sticker price (`$4.99`) flipping cleanly to unit price (`$0.5871 /oz`, `+17.65%` in `#B4232F` / `#FF7A7E`).
  4. Direct link to open that item's Case File (`/products/[id]`).
- Ends with one clear next action (`Explore the Wall of Shame` -> `/wall`).

### 3. Case Files (`/products/[id]`)
- **Navigation**: Breadcrumbs (`Story / Wall / [Product Name]`), Previous / Next SKU stepper buttons, and `Ctrl+K` ("Open a case") access.
- **One-Question Heading**: e.g., *"How did Northvale Kettle Corn rise 17.65% per ounce, and should you wait to buy?"*
- **Four Forensic Modules**:
  1. **Tape Measure Scrubber (`TapeMeasureScrubber`)**: A calibrated millimeter/ounce steel tape measure beneath an elevation drawing of the package. Dragging or clicking snapshot chips (ordinary button alternative) scrubs chronologically across `history` dates. At the `SCD2` shrink transition date, the package silhouette contracts physically to `new_size`, while ink-stamped **evidence tags** (`SCD2 SHIFT`, `FLAT SHELF TAG`, `P90 BREACH` when applicable) mark the exact dates. Includes a collapsible/toggleable `Table` view.
  2. **P10 to P90 Tide Forecast (`EChartBox`)**: Conformalized Quantile LightGBM 14-day forecast rendered as an aquamarine tide (`P10` promotional floor to `P90` upper bound band, dashed `P50` median, solid ink observed history). Includes the built-in `Chart / Table` toggle and source citation.
  3. **Attribution Balance Scale (`AttributionScale`)**: A mechanical jeweller's assay balance scale whose beam angle responds to the three TreeSHAP drivers (`Macro Cost Push`, `Package Shrinkage`, `Retailer Repricing`) balanced against the baseline (`base_value`) so the three signed contributions sum **exactly** to `predicted_unit_price - base_value`. Accompanied by the exact tabular breakdown.
  4. **Original Idea #7 (see below)**: Counterfactual Honest-Weight Tag, Six-Purchase Deficit Strip, and 14-Day Buy/Wait Timing Horizon.
- Ends with one clear next action (`Test your eye in Spot the Shrink` -> `/play`).

### 4. Spot the Shrink (`/play`, top section)
- **Interaction**: Presents two near-identical vector packages side by side (matched front billboard geometry, different subtle clues such as net weight text or hidden depth/fill). Visitor chooses `"Left shrank"` or `"Right shrank"` (buttons + keyboard `1` / `2`).
- **Reveal**: Upon selection, the jeweller's loupe glides across (`450ms`, instant under reduced motion) onto the shrunken package, illuminating its coral vanished slice and unit-price jump, alongside score tally across 4 fictional rounds.
- Ends with one clear next action (`Print your Receipt of What Never Arrived` -> `/play#receipt`).

### 5. The Receipt of What Never Arrived (`/play#receipt`)
- **Interaction**: Visitor checks or adjusts quantities for a weekly/annual basket from the 8 fictional SKUs (e.g., 1 bag of kettle corn every 2 weeks, 1 oat carton weekly).
- **Thermal Receipt**: Styled as an authentic narrow thermal slip (`340px` to `380px` max width, `JetBrains Mono` `tabular-nums`, serrated SVG edge, subtle paper texture). Prints line by line on generation (up to `650ms` total stagger; immediate full display under `prefers-reduced-motion: reduce`), listing each item's missing quantity per purchase, total **grams / fl oz / sheets paid for and not received over 52 weeks**, and the implied annual hidden surcharge in dollars.
- **Browser PNG Export**: A `"Save receipt as PNG"` button draws the receipt deterministically onto an offscreen HTML5 `<canvas>` (`2x` device pixel density, fictional sample watermark, crisp monospace alignment) and downloads `shrinkflation-receipt.png` with zero third-party image libraries.
- Also provides an accessible HTML summary table beneath/beside for screen readers and copy-paste.

### 6. Wall of Shame (`/wall`)
- **Dense Analytical Table**: Built on `@tanstack/react-table` with sortable columns (`Product`, `Lost Portion`, `Old to New Size`, `Shelf Price & Unit`, `True Unit Inflation`, `P90 Anomaly`).
- **Tiny Lost-Portion Silhouette in Every Row**: A `32 x 20 px` inline SVG package silhouette showing retained share in `--ink` / `--aqua-deep` outline and the vanished slice in `--alert-fill` (`#FF5A5F`), proportional to `weight_delta_pct`. Allows visual scanning of severity before reading a digit.
- **`Ctrl+K` Trigger**: Global header button and table hint read **`Open a case`** with `Ctrl+K` badge.
- **URL-Persisted State**: `?retailer=...&category=...&sort=...&dir=...` synchronized via Next.js router/URLSearchParams so filtered and sorted views survive reloads and browser Back navigation.
- **Mobile & Touch**: Minimum `44px` touch targets on selects, sort headers, and row actions. Below `640px`, renders compact, zero-overflow rows or stacked ledger cards so horizontal scroll never exceeds viewport width at `375px` and `320px`.

### 7. Original Idea #7 (Beyond the 6 Core Items, Checked Against Web Search)
Based on our search log, existing shrinkflation sites stop at backward-looking unit-price calculators or crowdsourced photo logs. None pair shrinkflation detection with a counterfactual weight-parity strip and calibrated forward-looking timing guidance. We introduce a cohesive two-part forensic feature on Case Files (`/products/[id]`):
1. **Counterfactual "Honest Price" Tag & Six-Purchase Deficit Strip**:
   - Places a greyed "If unit price stayed flat" counterfactual shelf tag beside the real shelf tag (e.g., `$4.24` honest-weight equivalent vs. `$4.99` actual sticker for `8.5 oz`, making the silent `$0.75` hidden markup legible at a glance).
   - Directly underneath, draws a **6-Purchase Specimen Strip**: 6 tiny proportional package silhouettes representing 6 routine shopping trips. The first 5 silhouettes fill completely; the 6th silhouette is truncated in coral (`#FF5A5F`) with a ruled caliper line showing total delivered mass across 6 trips (e.g., `5.10 of 6.00` old packages received).
2. **14-Day Conformal Buy/Wait Timing Horizon**:
   - Turns historical shrinkflation forensics into forward-looking timing: a single horizontal `P10 / P50 / P90` interval ruler displaying the calibrated probability (`drop_probability`) that waiting up to 14 days yields a promotional price drop (`expected_savings_pct`), paired with the plain-language `BUY` or `WAIT` verdict.

---

## 5. Typography, Color Tokens, and Surface Rules

### Font Stack (`next/font/google`)
Configure all three fonts in `src/app/layout.tsx` with `display: "swap"` and CSS variables:
1. **`Fraunces`** (`--font-serif`, weights `400`, `500`, `600`): Story headlines, section questions, pull observations, and case-file dossier headings.
2. **`Inter`** (`--font-sans`, weights `400`, `500`, `600`): Interface labels, body prose (max width `68ch`), navigation, glossary tooltips, table headers.
3. **`JetBrains Mono`** (`--font-mono`, weights `400`, `500`): Every numeric readout, price, delta, percentage, date, SKU identifier, thermal receipt line, and `Ctrl+K` shortcut key.
   - Mandatory `.num` utility: `font-family: var(--font-mono), ui-monospace, monospace; font-variant-numeric: tabular-nums lining-nums;`
   - Use true minus sign `−` (`U+2212`) or explicit `-` / `+` signs consistently in numeric displays, right-aligned in tables.

### Type Scale (4px Grid, Max Weight 600)

| Role | Size / Line-Height | Weight | Tracking | Font | Usage |
| --- | --- | --- | --- | --- | --- |
| `micro` | `12px / 16px` | `400` | `0.01em` | `Inter` / `Mono` | Axis ticks, source lines, timestamps (never smaller than `12px` for readable labels) |
| `label` | `13px / 18px` | `500` | `0.02em` | `Inter` | Eyebrows, table headers, nav links, glossary triggers |
| `body-sm` | `14px / 20px` | `400` | `0` | `Inter` | Table cells, captions, card descriptions |
| `body` | `16px / 24px` | `400` | `0` | `Inter` | Narrative prose, about page, explanations (`max-width: 68ch`) |
| `h3` | `18px / 26px` | `500` | `-0.01em` | `Inter` | Chart headings, module headers |
| `h2` | `24px / 30px` | `500` | `-0.015em` | `Fraunces` | Section headings, one-question page subheaders |
| `h1` | `30px / 36px` | `600` | `-0.02em` | `Fraunces` | Page and case-file titles (`24px / 30px` on `320px` to `480px`) |
| `hero` | `40px / 44px` | `600` | `-0.025em` | `Fraunces` | Opening bowl story headline (`28px / 32px` on mobile) |

### Color Tokens (Light Default + Dark Toggle)

Theme is controlled via `data-theme="light" | "dark"` on `<html>`, initialized before first paint by a synchronous inline `<script>` in `layout.tsx` (checking `localStorage("sd-theme")` then `prefers-color-scheme`, defaulting to `"light"` when unset so Light is always the default). Include `<meta name="color-scheme" content="light dark">` and update `viewport.themeColor` for both schemes.

| Token | Light (Default) | Dark | Semantic Role and WCAG AA Guardrails |
| --- | --- | --- | --- |
| `--bg` | `#F7FCFA` | `#070B0C` | Page background (lab paper / obsidian slate) |
| `--surface` | `#FFFFFF` | `#0E1517` | Specimen panels, tables, chart boxes |
| `--surface-2` | `#EAF7F3` | `#142023` | Tinted assay strips, zebra bands, active chips, sample banner |
| `--ink` (`--text`) | `#0B1F1C` | `#F0FDF9` | Primary text, observed series line, active headings (> 14:1 contrast) |
| `--muted` (`--text-muted`) | `#48635E` | `#96B0AA` | Secondary text, source lines, captions (> 5.5:1 on light and dark) |
| `--aqua` (`--accent-fill`) | `#7FFFD4` | `#7FFFD4` | Fills, highlights, lens rim ONLY. **Never use `#7FFFD4` as text on light `#F7FCFA` or `#FFFFFF`.** |
| `--aqua-deep` (`--accent`) | `#0A6F63` | `#7FFFD4` | Links, active nav underline, focus rings, interactive text (> 5.8:1 on light; > 14:1 on dark) |
| `--sea` (`--accent-2`) | `#38B2AC` | `#38B2AC` | Secondary chart lines, subtle active borders, button hover borders |
| `--alert` | `#B4232F` | `#FF7A7E` | Coral loss text, negative percentages, P90 breach labels (> 5.6:1 on light and dark) |
| `--alert-fill` | `#FF5A5F` | `#FF5A5F` | Graphic fills ONLY (vanished package slice, lost silhouette bar, chart loss line) |
| `--hairline` (`--border`) | `rgba(10, 111, 99, 0.16)` | `rgba(127, 255, 212, 0.14)` | `1px` structural dividers and panel borders |
| `--hairline-strong` | `rgba(10, 111, 99, 0.34)` | `rgba(127, 255, 212, 0.30)` | Control borders, active input outlines, sticky headers |

### Hairlines and Paper Grain Rules
- Structure pages with alignment and `1px solid var(--hairline)` borders (`2px` or `4px` max radius), never nested cards or heavy drop shadows.
- **Faint Paper Grain**: Apply a fixed, `pointer-events: none` full-viewport overlay using an inline SVG `<feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="3">` data-URI at `opacity: 0.025` (light) / `0.03` (dark) with `mix-blend-mode: multiply` (light) / `screen` (dark). Zero animation, zero external network request.

---

## 6. Motion Rules and Shared Tokens

- **Durations**:
  - `--dur-fast: 150ms` (button hover, focus transition, chip toggle)
  - `--dur-ui: 220ms` (drawer, glossary tooltip, tab/table switch, theme cross-fade; within `150 to 250 ms` UI window)
  - `--dur-story: 500ms` (loupe snap to target, Spot-the-Shrink reveal, balance scale settle)
  - `--dur-story-max: 700ms` (maximum cap for bowl era play step or thermal receipt line-by-line cascade)
- **Easing**:
  - `--ease-ui: cubic-bezier(0.2, 0.7, 0.2, 1)`
  - `--ease-lens: cubic-bezier(0.22, 1, 0.36, 1)`
- **Discipline**:
  - One focal animation at a time.
  - Never hijack scrolling; never block pointer or keyboard input while an animation runs; never autoplay anything longer than one brief opt-in sequence (and all Play buttons start paused).
  - **Signature moments only**: (1) Bowl noodle/seafood transition, (2) Loupe lens drag & reveal, (3) Tape measure package contraction, (4) Thermal receipt print. Everything else stays quiet.
- **Reduced-Motion Static Equivalence**:
  - CSS `@media (prefers-reduced-motion: reduce)` collapses transitions/animations to `0.01ms`.
  - Shared `useReducedMotion()` hook disables `requestAnimationFrame` tweening (`useTween`) and receipt staggering, rendering complete, high-clarity static states immediately on every step click or preset change.

---

## 7. Guided Visitor Path, Route Map, and Navigation

### Guided Narrative Sequence
1. **Story (`/` top)**: Real HCMC bowl observation (`55,000 VND` -> `70,000 VND`, `+27%`). Next action: `Inspect the shelf`.
2. **Shelf (`/#shelf`)**: Fictional unchanged-looking packages + draggable jeweller's loupe. Next action: `Open the Wall of Shame`.
3. **Wall (`/wall`)**: Dense sortable table with lost-portion silhouettes. Clicking any row opens its Case File.
4. **Cases (`/products/[id]`)**: Forensic dossier with tape measure scrubber, P10 to P90 tide, TreeSHAP balance scale, and counterfactual tag. Next action: `Try Spot the Shrink` (`/play`).
5. **Spot & Receipt (`/play` and `/play#receipt`)**: Two-package challenge followed by the printable/downloadable annual thermal receipt.
6. **Deep Dives & Transparency (`/macro-health`, `/history`, `/about`)**: Accessible via footer, `Ctrl+K`, and `/about` links.

Every step has one primary next-step link and can be skipped at any moment via the sticky header or `Ctrl+K`.

### Complete Route Map

| Route | Title / Screen Question | Owner | Purpose |
| --- | --- | --- | --- |
| `/` | *"Same craving. 27% more money. Less in the bowl."* + *"What is hiding behind identical shelves?"* | `story` | Opening bowl narrative + Lens Shelf (`#shelf`) |
| `/wall` | *"Which grocery staples shrank most per unit?"* | `wall` | Dense sortable Wall of Shame with row silhouettes and URL state |
| `/products/[id]` | *"How much did [Product] shrink, and should you wait to buy?"* | `case` | Tape measure scrubber, CQR P10 to P90 tide, TreeSHAP balance scale, counterfactual tag |
| `/play` | *"Can you spot the shrunken pack, and what does it cost you a year?"* | `story` | Spot the Shrink challenge + Thermal Receipt (`#receipt`) with PNG export |
| `/macro-health` | *"How does shelf unit inflation compare with CPI, and is the model calibrated?"* | `health` | Macro CPI/PPI vs. Shelf chart + MLOps Wilson coverage & drift panel |
| `/history` | *"What has the collection pipeline saved so far?"* | `health` | Live/unavailable DB ingestion counts and freshness status |
| `/about` | *"How does Shrinkflation Detective work, and what is real vs. sample?"* | `health` | Methodology, ODbL / FRED notes, roadmap gaps, `#disclaimer` anchor |
| `not-found.tsx` | *"Case file not found under the lens"* | `foundation` | Designed 404 page with loupe graphic and direct links back to `/`, `/wall`, `Ctrl+K` |

### Header & Footer Contracts

- **Header (`foundation`)**:
  - Left: Brand logo slot (`160 x 32` desktop lockup switching `-light` / `-dark` SVG with theme, `32 x 32` symbol on `< 480px`, `12px` clear space).
  - Center/Left-Center Nav (plain names, active route highlighted with `--aqua-deep` underline and text): **`Story`** (`/`), **`Shelf`** (`/#shelf`), **`Wall`** (`/wall`), **`Cases`** (`/products/sku-nv-001`), **`Receipt`** (`/play#receipt`), **`About`** (`/about`).
  - Right controls: Theme Toggle (`Light` / `Dark` icon button, `>= 44px` touch target) + **`Open a case`** `Ctrl+K` command trigger (`CommandPalette.tsx`).
- **Footer (`foundation`)**: Appears on every route. Matches the column discipline of `macro-event-lab/web/src/components/Footer.tsx` (without any email link):
  - Brand column: theme-aware logo mark, one-line promise (*"Calibrated unit-price forensics for everyday groceries."*), sample/freshness status indicator, and 3 icon links (`GitHub`, `LinkedIn`, `Portfolio`, using Lucide icons, no email link).
  - **Explore**: links to all screens (`Story`, `Shelf`, `Wall of Shame`, `Case Files`, `Spot & Receipt`, `Macro & MLOps`, `Price History`, `About`).
  - **Data**: `Open Prices` (ODbL, crowdsourced price tags, none shown in preview), `Open Food Facts` (ODbL, package net-weight metadata), `FRED` (only cited with its role or rendered conditionally where macro series appear).
  - **Project**: `Source code`, `Method` (`/about`), `Build notes` (`/about#roadmap`), `Report an issue`.
  - **Bottom Bar**: `(c) 2026 Cao Thien An Nguyen` plus the **verbatim disclaimer**:
    > Shrinkflation Detective is an independent educational and research project. Products, brands, retailers and figures on this preview are fictional sample data, apart from the clearly labeled opening story. Nothing here is financial, legal or purchasing advice, or an allegation about any real company. Forecasts are illustrative and may be wrong. Check real prices and package labels yourself. Not affiliated with or endorsed by any retailer, manufacturer or data provider.

---

## 8. Component and Ownership Contracts by Worker

### 1. `foundation`
- **Owns**: `src/app/layout.tsx`, `src/app/globals.css`, `src/app/manifest.ts`, `src/app/not-found.tsx`, `src/app/opengraph-image.png` (or dynamic `opengraph-image.tsx`), `src/components/Header.tsx`, `src/components/Footer.tsx`, `src/components/ThemeToggle.tsx`, `src/components/CommandPalette.tsx`, `src/components/SampleBanner.tsx`, `src/components/GlossaryTerm.tsx`, `src/components/Icon.tsx`, `src/hooks/useReducedMotion.ts`, `src/hooks/useTween.ts`.
- **Requirements**:
  - Load `Fraunces`, `Inter`, and `JetBrains_Mono`; expose `--font-serif`, `--font-sans`, `--font-mono`.
  - Pre-paint inline `<script>` setting `data-theme` (`light` default) before React hydrates; zero flash of wrong theme.
  - `GlossaryTerm` must open on click/tap as well as hover/focus (using `aria-expanded` and Escape to close) so mobile touch users can read definitions cleanly.
  - `SampleBanner` stays visible across fictional catalog routes (may stay subtle on `/` while clearly separating the labeled real opening bowl story from fictional products).
  - `CommandPalette` reads `"Open a case"` and lists all 7 routes plus all 8 fictional SKUs.

### 2. `story`
- **Owns**: `src/app/page.tsx`, `src/app/play/page.tsx`, `src/components/BowlStory.tsx`, `src/components/LensShelf.tsx`, `src/components/JewellersLoupe.tsx`, `src/components/SpotTheShrink.tsx`, `src/components/ThermalReceipt.tsx`.
- **Requirements**:
  - Zero external chart/animation dependencies needed; pure SVG/Canvas 2D + Pointer Events + `useTween` / `useReducedMotion`.
  - Bowl story displays `Real observation, illustrated`, scrubs `55,000 VND` -> `70,000 VND` (`+27%`), never prints a % for missing seafood.
  - Lens shelf supports drag, keyboard focus/arrow movement, specimen click-to-snap, and `"Inspect all"` button toggle.
  - Thermal receipt exports a crisp `2x` Canvas PNG locally (`receipt.toDataURL("image/png")`), works on mobile at `320px` and `375px` without horizontal overflow, and updates URL query params for basket state if shared.

### 3. `wall`
- **Owns**: `src/app/wall/page.tsx`, `src/components/WallOfShameTable.tsx`, `src/components/LostPortionGlyph.tsx`.
- **Requirements**:
  - Syncs `retailer`, `category`, `sort`, and `dir` to the URL search params so browser reload and Back preserve state.
  - Renders `LostPortionGlyph` (`32 x 20 px` inline SVG) in every row showing retained vs. lost coral slice.
  - Meets `>= 44px` touch target height on controls and mobile rows; zero horizontal scroll at `375px` and `320px` (collapse secondary columns or render responsive ledger rows below `640px`).
  - Displays `"Open a case"` `Ctrl+K` hint beside filters.

### 4. `case`
- **Owns**: `src/app/products/[id]/page.tsx`, `src/components/ProductInspectorView.tsx`, `src/components/TapeMeasureScrubber.tsx`, `src/components/AttributionScale.tsx`, `src/components/CounterfactualAssay.tsx`.
- **Requirements**:
  - Breadcrumbs + Previous / Next SKU links computed deterministically from `FICTIONAL_PRODUCTS`.
  - `TapeMeasureScrubber` reads `history`, supports drag/range slider + step buttons + table fallback, and updates `?t=<index>` in URL.
  - `EChartBox` forecast tide respects active light/dark theme tokens and provides its `Table` toggle.
  - `AttributionScale` verifies `base_value + macro_cost_push + package_shrinkage + retailer_repricing === predicted_unit_price` visually on the scale and in the accompanying table.
  - `CounterfactualAssay` renders Original Idea #7 (Counterfactual Honest-Weight Tag + 6-Purchase Deficit Strip + 14-Day Buy/Wait Horizon).

### 5. `health`
- **Owns**: `src/app/macro-health/page.tsx`, `src/app/history/page.tsx`, `src/app/about/page.tsx`, `src/components/MacroHealthView.tsx`, `src/components/PriceHistoryStatus.tsx`, `src/components/charts/EChartBox.tsx` (theme-aware upgrade in coordination with `case`).
- **Requirements**:
  - Upgrade `EChartBox` to watch `data-theme` (via `MutationObserver` or theme context) and supply theme-resolved colors so charts render cleanly in both light `#F7FCFA` and dark `#070B0C` modes.
  - `/about` documents: method (SCD2 unit normalization, Conformalized Quantile LightGBM, TreeSHAP), sources (Open Prices & Open Food Facts under ODbL, explicitly noting none are displayed in this preview; FRED series role), what is not built yet, and the verbatim disclaimer under `id="disclaimer"`.

---

## 9. Craft Library Evaluation and Recommendation

All five requested libraries were evaluated for license compatibility, gzipped bundle footprint, React 19 / Next 16 compatibility, and fit against our `< 2.5 s` LCP and `60 fps` budgets. **No packages were installed.**

| Library | License | Min+Gzip Bundle Cost | Assessment | Decision |
| --- | --- | --- | --- | --- |
| `motiondivision/motion` (`motion`) | MIT (core; Motion+ is paid) | ~22 to 43 KB full; **~5 KB** (`m` + `LazyMotion`); ~3.3 KB (`useAnimate` mini) | Clean declarative springs and `MotionConfig reducedMotion="user"`. Optional if spring feel is desired on loupe snap. | **Optional fallback (max 1)** via `m` + `LazyMotion` only if owner wants spring physics |
| `greensock/GSAP` (`gsap`) | Proprietary "No Charge" commercial license (Webflow terms; not OSI/MIT) | ~23 to 27 KB core (plus plugins) | Non-OSI license clause restricting competing visual builders; heavier than `LazyMotion`. | **Reject** |
| `darkroomengineering/lenis` (`lenis`) | MIT | ~3.6 to 4 KB | Smooth-scroll inertia hijacks native scroll, directly violating the motion brief ("Never hijack scrolling"). | **Reject** |
| `pmndrs/react-three-fiber` (`@react-three/fiber` + `three`) | MIT | ~160 to 180+ KB combined | Heavy WebGL footprint threatens `< 2.5 s` LCP on mobile; 2D SVG/Canvas gives sharper hairline rules and instant reduced-motion parity. | **Reject** |
| `magicuidesign/magicui` (`magicui`) | MIT (core snippets; Pro paid) | 0 KB base (copy-paste; pulls in `motion`) | Decorative SaaS landing effects (shimmer, bento glow) clash with banned patterns and gem-lab minimalism. | **Reject** |

### Final Library Recommendation (For Owner Approval)
- **Recommended: ZERO new runtime animation or graphics libraries.**
  - Existing stack (`next` 16.4.6, `react` 19.3.1, `echarts` 6.1.0, `@tanstack/react-table` 8.21.3, `cmdk` 1.1.1, `lucide-react` 1.86.0) combined with native **SVG**, **HTML5 Canvas 2D** (bowl illustration + browser PNG receipt export), **CSS transitions/keyframes**, **Pointer Events** (`setPointerCapture` for the loupe and tape measure), and a 40-line `useTween` / `useReducedMotion` hook covers every signature interaction at **0 KB extra dependency cost** and **0 React 19 compatibility risk**.
- **Allowed Single Alternative (only if owner prefers declarative spring physics): `motion` (`motion/react-m` + `LazyMotion`)**: MIT license, **~5 KB gzipped**, wrapping only the loupe and Spot-the-Shrink reveal.

---

## 10. Quality, Accessibility, and Verification Gates

Every implementation PR/worker must satisfy before completion:
1. **WCAG AA contrast**: `>= 4.5:1` for text and `>= 3:1` for UI controls/chart marks in both light (`#F7FCFA`) and dark (`#070B0C`) themes.
2. **Responsive zero-overflow**: Verified at `320px`, `375px`, `768px`, and `1280px` with zero horizontal page scroll (`scrollWidth <= clientWidth`).
3. **Touch & Keyboard**: All interactive targets `>= 44 x 44 px` on touch; full Tab/Enter/Space/Arrow/Escape support on bowl scrubber, loupe, tape measure, glossary tooltips, table rows, and `Ctrl+K` palette.
4. **No Emoji / No Dash Punctuation**: Zero emoji/pictographs (`node scripts/check_no_emoji.mjs` or equivalent check if present), zero em dashes (`U+2014`), zero en dashes (`U+2013`), and zero spaced hyphens used as punctuation.
5. **No Tracking / No Secrets**: Zero third-party scripts or analytics; strictly fictional brands and figures outside the clearly labeled opening story.
