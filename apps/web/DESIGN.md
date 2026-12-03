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

---

## 11. Round 2 Specification: Phone-First Architecture

Reference device: **iPhone 17 upright (`402 x 874` CSS px at 3x)** with ~`62 px` top safe area (Dynamic Island) and ~`34 px` bottom safe area (home indicator). Emulation in Chromium/Playwright is NOT a physical iPhone and must always be reported as emulation. Check viewports in order: **`402 x 874`**, **`375 x 812`**, **`320 x 568`**, and **`1440 x 900`**.

### Viewport, Safe Areas, and Height Units
- Export `viewportFit: "cover"` inside `export const viewport: Viewport` in `src/app/layout.tsx` so `env(safe-area-inset-top)`, `env(safe-area-inset-bottom)`, `env(safe-area-inset-left)`, and `env(safe-area-inset-right)` resolve on notched/island phones.
- Replace `min-h-screen` (`100vh`) with `min-h-dvh` (`100dvh`) in `src/app/layout.tsx` and use `dvh` for full-height overlays and bottom-sheet `max-height: 82dvh` so mobile browser chrome never clips controls.
- Keep `padding-bottom: calc(68px + env(safe-area-inset-bottom))` on `<main>` or `<body>` below `lg` (`1024px`) so the fixed bottom navigation bar never obscures footer links or page actions.
- Reserve first-screen framing: on `402 x 874`, the opening screen of every route shows its primary `<h1>` question and main visual object above the fold (no tall stacked header + tall multi-line banner pushing content off-screen).

### Compact Scroll-Reactive Header (`<= 56 px`)
- Replace the two-row mobile header in `src/components/Header.tsx` (`min-h-14` + second `<nav aria-label="Compact navigation">` row) with a **single compact bar `<= 56 px` tall** (`height: 52px` to `56px` plus `env(safe-area-inset-top)` padding when pinned at top).
- **Hide on scroll down, return on scroll up**: Track scroll delta via a passive `scroll` listener + `requestAnimationFrame`. Once scrolled past `64px` downward (and no dialog/sheet is open), translate the header off-screen (`transform: translateY(calc(-100% - env(safe-area-inset-top)))`) over `--dur-fast` (`150ms`); reveal immediately on upward scroll (`>= 8px` delta) or focus-within. Disabled (`transform: none`) when `prefers-reduced-motion: reduce` is active (static sticky header or clean in-flow header).
- **Visible brand name on phones**: Render the selected compact horizontal lockup (`116px` to `136px` wide on `320px` to `402px`, `160px` on desktop) so **"Shrinkflation Detective"** remains legible in the `402px` phone header alongside the `EN / VI` switch, Theme toggle, and `Open a case` search trigger (icon-only `44 x 44 px` button on `< 640px`, text + optional shortcut badge on desktop).

### Thumb-Reach Bottom Navigation Bar (`< 1024px`)
- Render a fixed bottom navigation bar on `< 1024px` (`padding-bottom: env(safe-area-inset-bottom)`, `min-height: 56px` content row) containing 5 thumb-reachable destinations (`Story`, `Shelf`, `Wall`, `Cases`, `Receipt`) with Lucide icons (`20px`) + short `11px` to `12px` labels, each item at least `44 x 44 px`, `aria-current="page"` highlighted in `--aqua-deep`. Secondary routes (`About`, `Author`, `Macro & MLOps`, `Price History`) sit one tap away inside the Contents sheet and `Open a case` sheet.

### Collapsible Sample Data Notice Badge
- Replace the full-width multi-line `SampleBanner.tsx` block above the header with a **compact 1-line pill/badge** (`min-height: 36px` visual strip with `44px` hit target, staying pinned/accessible below the header or bottom-left clear of the Contents pill while scrolling) reading `Sample data` (with an info icon and subtle expand chevron).
- Tapping the badge expands a compact popover/drawer (`aria-expanded`, `Escape` and outside-tap to close) containing the full explanation (*"Catalog products, brands, retailers, and figures are fictional sample data. Only the opening Ho Chi Minh City bowl story is a real observation, illustrated."*) and the `/about#disclaimer` link.

### Phone Interaction, Inputs, Touch Targets, and Manifest Hygiene
- **Touch targets `>= 44 x 44 px`**: Audit and enforce `min-h-[44px] min-w-[44px]` across EVERY interactive control on all breakpoints (removing `sm:min-h-[32px]` regressions in `Footer.tsx`, adding `min-h-[44px]` to `Data` column external links and `Read full disclaimer` in `Footer.tsx`, `44px` tap targets on `EN`/`VI` switch options, and `44px` close/step buttons).
- **Bottom sheets on phones (`< 768px`)**: `ContentsSheet`, `CommandPalette` (`Open a case`), and `GlossaryTerm` mobile tooltips render as anchored bottom sheets (`border-radius: 12px 12px 0 0`, top drag handle, `touch-action: none` on handle for downward drag dismissal, backdrop tap, `Escape`, focus trap, body scroll lock, focus restoration).
- **Prevent iOS Safari auto-zoom (`>= 16px` inputs)**: Set `font-size: 16px` (`text-base`) on `<select>` filters in `WallOfShameTable.tsx`, `<Command.Input>` in `CommandPalette.tsx`, and any future text/search/number `<input>`.
- **Zero hover-only info & no `Ctrl+K` hint on touch**:
  - Hide `<kbd>Ctrl+K</kbd>` via `@media (hover: none), (pointer: coarse)` (not merely viewport width, so wide iPads also omit keyboard shortcut hints), and replace `"Press Ctrl+K to open a case"` error/empty copy in `not-found.tsx` and `products/[id]/page.tsx` with `"Use Open a case to jump to any SKU"`.
  - All rail labels, glossary definitions, and chart values remain accessible via tap/click (`Chart / Table` toggle and click tooltips).
- **Manifest, themeColor, and Apple touch icon**:
  - Standardize on `src/app/manifest.ts` (`/manifest.webmanifest`, `background_color: "#F7FCFA"`, `theme_color: "#F7FCFA"`), remove stale `site.webmanifest` references from `brand/build_icons.py` (or emit `manifest.webmanifest` cleanly), verify `apple-touch-icon.png` (`180 x 180` opaque RGB), and dynamically sync `<meta name="theme-color">` (`#F7FCFA` light / `#070B0C` dark) when the user toggles `ThemeToggle`.

---

## 12. Table of Contents Rail and Contents Bottom Sheet

Architecture matches `macro-event-lab/web` (`SectionRail.tsx`, `lib/rail.ts`, `styles/reading.css`) adapted to Shrinkflation Detective's steel tape-measure aesthetic:

- **Active-Section Detection (`src/lib/rail.ts`)**:
  - Constant `READ_LINE = 0.35`. A section becomes current once its `getBoundingClientRect().top <= window.innerHeight * 0.35`; the first section is current before any passes; the last section is current once `window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4` (ensuring short closing sections like `#disclaimer` or `#next` always highlight).
  - Passive `scroll` and `resize` listeners re-compute active section index without layout thrashing.
- **Desktop Tape-Measure Rail (`>= 1180px`)**:
  - `.with-rail` two-column grid (`grid-template-columns: 168px minmax(0, 1fr); gap: 32px;`).
  - `.section-rail` sits `position: sticky; top: 28vh; align-self: start;` with a vertical `1px` tape-measure spine and fine tick marks (`4px` minor ticks, `8px` section marks) that fill/accent in `--aqua-deep` up to the current section progress.
  - Current section shows its emphasized `10px` aqua marker + label; inactive labels fade in (`opacity: 1`, `transform: none`) on `.section-rail:hover` or `:focus-within`. Clicking glides smoothly (`behavior: prefersReducedMotion() ? "auto" : "smooth"`).
- **Mobile/Tablet Floating Pill & Draggable Contents Sheet (`< 1180px`)**:
  - Floating pill (`min-height: 44px`, bottom-right above the bottom nav bar + `env(safe-area-inset-bottom)`) displays a list icon + tabular counter (`2 / 5` in `.num`).
  - Tapping opens a modal bottom sheet (`role="dialog"`, `aria-modal="true"`, `aria-labelledby="contents-title"`) containing:
    1. Top drag handle supporting downward swipe (`pointerdown` / `pointermove` / `pointerup` via `transform: translateY(...)` + velocity/threshold dismiss at `> 88px`).
    2. Section links (`>= 44px` height, current highlighted with `aria-current="location"`).
    3. Compact `EN` / `VI` language switch and `Open a case` action for one-handed access.
  - Accessibility lifecycle: focus moves into sheet on open, `Tab` / `Shift+Tab` stays trapped inside sheet controls, `Escape` / backdrop tap / Close button / swipe-down closes and restores focus to the floating pill, `html.contents-open` locks background scroll, and resizing `>= 1180px` closes the sheet automatically.
- **Scroll Margin & Hash Preservation**:
  - Every target section uses `.rail-target` with `scroll-margin-top: calc(72px + env(safe-area-inset-top))`.
  - Clicking a rail or sheet link updates the URL hash (`window.history.replaceState(null, "", "#" + id)`) without triggering a Next.js scroll reset.
- **Per-Route Section Inventory**:
  - `/` (Story & Shelf): `bowl` ("The bowl"), `shelf` ("Lens shelf"), `next-wall` ("Next step")
  - `/wall`: `filters` ("Filters"), `ledger` ("Wall of Shame"), `index-notes` ("Index notes")
  - `/products/[id]`: `overview` ("Summary"), `tape-measure` ("Tape measure"), `forecast` ("14d tide"), `attribution` ("Balance scale"), `counterfactual` ("Honest weight")
  - `/play`: `spot` ("Spot the shrink"), `receipt` ("Thermal receipt")
  - `/about`: `method` ("Method"), `sources` ("Data sources"), `author` ("Author"), `roadmap` ("Build notes"), `disclaimer` ("Disclaimer")
  - `/macro-health`: `macro-chart` ("CPI vs. shelf"), `mlops` ("Calibration & drift")

---

## 13. Smoothness, View Transitions, CLS, and LCP Engineering

### Verified Next.js 16.4.6 & React 19.3.1 Support
Inspection of installed packages in `apps/web/node_modules/` confirmed:
1. **React `19.3.1`** (`node_modules/react/cjs/react.production.js` and `@types/react/index.d.ts`) exports stable `ViewTransition` (`Symbol(react.view_transition)`) and `addTransitionType(type: string)`.
2. **Next.js `16.4.6`** (`node_modules/next/dist/server/config-shared.d.ts` and `config-schema.js`) does **NOT** include `experimental.viewTransition`; instead, `next/link` (`link.d.ts`) and `AppRouterInstance` (`app-router-context.shared-runtime.d.ts`) expose `transitionTypes?: string[]` on `<Link>` and `router.push/replace` for integration with React `<ViewTransition>`.
3. **Recommended Transition Layer (`src/lib/viewTransition.ts`)**:
   - Use React `<ViewTransition>` + `<Link transitionTypes={...}>` where App Router triggers transitions, paired with a safe progressive helper wrapping `document.startViewTransition` for imperative UI switches (e.g., locale toggle, Spot-the-Shrink reveal, sheet transitions).
   - **Instant Fallback**: If `typeof document.startViewTransition !== "function"` OR `useReducedMotion()` is true, execute the callback synchronously with zero delay.
   - **Shared-Element & Directional Moments**:
     - Package silhouette continuity (`view-transition-name: pack-specimen-${id}`) connecting `/wall` and `/#shelf` specimen cards to the Case File `TapeMeasureScrubber` pack silhouette.
     - Directional slide (`case-prev` / `case-next` transition types) on Case File `Previous SKU` / `Next SKU` buttons (`220ms`, `--ease-ui`).

### Pointer, `requestAnimationFrame`, and Compositor Discipline
- Animate ONLY `transform` and `opacity` (plus SVG `transform` / `stroke-dashoffset`).
- During continuous pointer drags (Bowl scrub, Jeweller's Loupe drag, Tape Measure caliper drag, bottom-sheet drag), perform visual updates in a coalesced `requestAnimationFrame` callback driving direct DOM/SVG `transform` or attributes via refs; commit React state and `history.replaceState` query updates only on discrete index changes or `pointerup`.

### Root-Cause Fix for Case File CLS `0.341` and Static `"Loading forensic dossier"`
- **Verified Root Cause**: `TapeMeasureScrubber.tsx` (`src/components/case/TapeMeasureScrubber.tsx:4`) and `WallOfShameTable.tsx` call Next's `useSearchParams()`. Under static export (`output: "export"`), `useSearchParams()` forces `src/app/products/[id]/page.tsx` and `src/app/wall/page.tsx` to wrap the primary view in `<Suspense fallback={<DataStatePanel state="loading" title="Loading forensic dossier" ... />}>`. Inspection of `apps/web/out/products/sku-nv-001/index.html` confirmed that static HTML contains `"Loading forensic dossier"` (`~150px` tall) with zero `ProductInspectorView` markup, causing a `~1650px` vertical expansion on hydration (**CLS `0.341`**).
- **Mandatory Fix**:
  1. Remove `useSearchParams()` and `useRouter().replace` for query-param reading/writing in `TapeMeasureScrubber.tsx` and `WallOfShameTable.tsx`. Read `window.location.search` inside `useEffect` (defaulting cleanly to the SSR-safe baseline index/sort) and update query parameters via `window.history.replaceState(null, "", nextUrl)`.
  2. Remove the outer `<Suspense>` loading fallback wrappers in `src/app/products/[id]/page.tsx` and `src/app/wall/page.tsx` so the full Case File dossier and Wall of Shame table prerender directly into static HTML (`out/`).
  3. Reserve explicit heights (`height={300}` container) on `EChartBox`, `BowlStory`, and SVG specimens (`width`/`height` + `aspect-ratio`). Target **CLS `< 0.05`** (strictly `< 0.1`).

### Root-Cause Fix for Phone LCP `2.57 s` and JS Weight Budget
- **Verified Root Cause**: `EChartBox.tsx` imports the full package synchronously (`import * as echarts from "echarts"`), producing a **`1,106.6 KB` raw** JS chunk (`09l-uruu9p4eu.js`) out of `1,984.1 KB` total JS in `out/`.
- **Mandatory Fix**:
  1. Switch `EChartBox.tsx` to dynamic `import("echarts/core")` + `echarts/charts` (`LineChart`) + `echarts/components` (`GridComponent`, `TooltipComponent`, `LegendComponent`) + `echarts/renderers` (`CanvasRenderer`), loaded asynchronously inside `useEffect` (optionally gated on `IntersectionObserver` or `requestIdleCallback`) while rendering a theme-matched `300px` skeleton/table shell immediately.
  2. Keep `/` (`BowlStory` + `LensShelf`) 100% free of ECharts and `@tanstack/react-table`.
  3. Zero new animation libraries (`0 KB` added). Target **LCP `< 2.0 s`** on `402 x 874` fast-4G mobile emulation and report exact initial/route JS weights (raw + gzipped) in verification.

---

## 14. Bilingual Specification: English and Vietnamese

### Routes, Persistence, and Zero-Flash Switching
- **Routes**: English remains default at existing URLs (`/`, `/wall`, `/products/[id]`, `/play`, `/macro-health`, `/history`, `/about`). Vietnamese pages are statically prerendered under `/vi/` (`/vi/`, `/vi/wall`, `/vi/products/[id]`, `/vi/play`, `/vi/macro-health`, `/vi/history`, `/vi/about`).
- **Two-State `EN` / `VI` Switch**:
  - Visible in the compact header on every screen (including `320px` and `402px` phones) AND inside the mobile Contents sheet.
  - Two-state segmented control (`EN` | `VI`), **no country flags**, `min-height: 44px` and `min-width: 44px` per segment, `aria-current="true"` / `aria-pressed` on the active locale.
- **State Preservation**:
  - Switching calls `switchLocaleHref(pathname, window.location.search, window.location.hash, targetLocale)` and persists `localStorage.setItem("sd-lang", targetLocale)`.
  - Preserves exact screen, `#section` hash, query parameters (`?t=`, `?bowl=`, `?basket=`, `?retailer=`, `?category=`, `?sort=`, `?dir=`), and `data-theme` (`light` / `dark`) with zero theme or language flash.
- **HTML Metadata & Share Assets**:
  - Set `<html lang="en">` on English routes and `<html lang="vi">` on `/vi/` routes statically at build time (no client-side `<html lang>` flash).
  - Emit `<link rel="alternate" hreflang="en" ...>`, `hreflang="vi"`, and `hreflang="x-default"` via Next `metadata.alternates.languages`.
  - Provide localized `title`, `description`, and Open Graph share images (`og-image.png` for EN, `og-image-vi.png` for VI).

### Dictionary, Formatting, and Typography Rules
- **Flat Dictionaries (`src/i18n/en.json`, `src/i18n/vi.json`)**:
  - Identical flat dot-namespaced keys enforced at compile time (`type TranslationKey = keyof typeof en`), supporting `{name}` interpolation placeholders. Never glue sentences from fragmented strings.
- **Terminology Guardrails**:
  - Brand names (`Northvale`, `Harborlight`, etc.), project name (`Shrinkflation Detective`), package units (`oz`, `fl oz`, `ml`, `sheets`, `count`), and `TreeSHAP` remain verbatim in Vietnamese, paired with a plain Vietnamese explanation on first appearance.
  - Keep `Real observation, illustrated` (`Quan sát thực tế, minh họa`), `55,000 VND` -> `70,000 VND`, `+27%`, and **never add a percentage for the missing seafood**.
  - Footer verbatim English disclaimer stays verbatim on English pages and receives an accurate full-meaning Vietnamese translation on `/vi/` pages.
- **`Intl` Formatting (`src/i18n/format.ts`)**:
  - Format numbers and dates with `Intl.NumberFormat` / `Intl.DateTimeFormat` (`en-US` vs. `vi-VN`) **without currency conversion** (USD catalog prices remain `$4.99`; VND noodle prices remain `55,000 VND`).
  - Fix unit-price formatting defect: strip any leading `$` in `unit_label` (or split `unit_noun` cleanly) so `$0.5871 /oz`, `/ml`, `/count` never prints `$0.5871 $/oz`.
- **Vietnamese Font Subset & Diacritic Safety**:
  - Load `subsets: ["latin", "vietnamese"]` for `Fraunces` and `Inter` in `src/app/layout.tsx` (and `latin-ext`/`vietnamese` fallback on `JetBrains_Mono`).
  - Enforce `line-height >= 1.45` on body prose and `>= 1.25` on display headings (`h1`/`h2`/`hero`) with `overflow-y: visible` on heading containers so stacked Vietnamese tone/vowel marks never clip.

---

## 15. Author Section (`#author` on `/about` and `/vi/about`)

Add an `<section id="author" className="rail-target">` dossier card on `/about` and `/vi/about` matching the verified facts in `macro-event-lab/web/src/components/AuthorCard.tsx` **only** (omitting any email address per repository rules):

- **Name**: `Cao Thien An Nguyen`
- **Role**: `Data Science and Economics, University of Wisconsin-Madison`
- **Bio**: From Ho Chi Minh City, Vietnam, now in Madison, blending economics with data science to turn raw price and package data into readable stories, trusting numbers only after checking when they were first observed.
- **Fun Fact (`mì xào giòn index (2025)`)**: `52 plates` (one plate a week through all of 2025, zero revisions since first print).
- **Links (4 only, `>= 44 x 44 px` touch targets, no email)**:
  - Portfolio (`https://aansensei.dev`)
  - LinkedIn (`https://www.linkedin.com/in/cao-thien-an-nguyen`)
  - GitHub (`https://github.com/aansensei`)
  - Source code (`https://github.com/aansensei/shrinkflation-detective`)
- **Discoverability**: Listed in the `/about` TOC rail/sheet (`#author`), Footer `Project` column, Command Palette (`Open a case`), and Author anchor/tab.

---

## 16. New Logo Directions (Pre-Selection Specification)

Three original geometric SVG directions have been authored for owner selection prior to replacing `brand/` and `public/brand/` (all flat shapes surviving `16px`, aquamarine palette `#0A6F63`, `#7FFFD4`, `#0B1F1C` / `#F0FDF9` plus max one warm coral accent `#FF5A5F`, zero gradients, zero pale enclosing boxes):

1. **Direction 1: Loupe Clipped A**
   - Bold chamfered capital `A` specimen swept by a diagonal jeweller's loupe ring (`#7FFFD4` / `#0A6F63`) with a `#FF5A5F` coral notched corner slice acting as the vanished-weight crossbar.
   - Wordmark typeface: **`Bricolage Grotesque`** (`700`/`600`, SIL Open Font License 1.1).
2. **Direction 2: Sleuth Cap A**
   - Playful, confident capital `A` topped with a jaunty tilted detective brim and coral band accent (`#FF5A5F`), with an aquamarine ocular glint dot inside the `A` counter.
   - Wordmark typeface: **`Fredoka`** (`600`/`500`, SIL Open Font License 1.1).
3. **Direction 3: Caliper Lens A**
   - Architectural rounded-pillar capital `A` framing a central `#7FFFD4` loupe ring and bottom-right handle, with a `#FF5A5F` coral shrink-tick notch on the right caliper leg.
   - Wordmark typeface: **`Plus Jakarta Sans`** (`800`/`600`, SIL Open Font License 1.1).

Once the owner selects one direction, `logo` converts the chosen wordmark cleanly to vector `<path>` outlines and updates `brand/build_icons.py` to regenerate all SVGs, favicons, Apple touch icon, `manifest.webmanifest` icons, and localized OG images.

---

## 17. Concrete Fix Blueprint for All 17 Verified Defects

| # | Defect | Verified Root Cause & File | Round 2 Fix | Owner |
| --- | --- | --- | --- | --- |
| 1 | Phone header too tall (`~100px+`) & never hides on scroll | `Header.tsx` renders 2 rows `< lg` (`min-h-14` + `Compact navigation` row) | Single row `<= 56px` hiding on scroll down, returning on scroll up; move nav to thumb-reach bottom bar + Contents sheet | `shell` |
| 2 | Mobile header drops brand name `< 480px` | `globals.css` hides `.brand-lockup-desktop` `< 480px`, showing `symbol-light.svg` only | Render compact horizontal lockup with visible name at `320px` and `402px` | `shell` + `logo` |
| 3 | Tall `SampleBanner` pushes first-screen bowl heading down on `402x874` | `SampleBanner.tsx` renders full multi-line bar above sticky header | Collapse into `<= 36px` 1-line sample badge expanding full disclaimer on tap | `shell` |
| 4 | Missing `viewport-fit=cover`, `env(safe-area-inset-*)`, `dvh` | `layout.tsx` omits `viewportFit: "cover"` and uses `min-h-screen` | Add `viewportFit: "cover"`, `min-h-dvh`, and `env(safe-area-inset-*)` top/bottom padding | `shell` |
| 5 | No thumb-reach primary nav on phones | `< 1024px` nav sits at top of page | Add fixed bottom nav bar (`5` primary items, clear of `34px` home indicator) | `shell` |
| 6 | Footer links fail `44 x 44 px` touch target rule | `Footer.tsx` uses `sm:min-h-[32px]` and omits `min-h-[44px]` on `Data` links & disclaimer link | Enforce `min-h-[44px]` on all footer links at every viewport size | `shell` |
| 7 | Inputs `< 16px` trigger iOS Safari auto-zoom | `WallOfShameTable.tsx` `<select>` uses `text-xs` (`12px`); `CommandPalette.tsx` input uses `text-sm` (`14px`) | Set `text-base` (`16px`) on all `<select>`, `<input>`, and `Command.Input` elements | `shell` + `pages` |
| 8 | `Ctrl+K` hint shown on touch devices | `Header.tsx`, `not-found.tsx`, `products/[id]/page.tsx` display `Ctrl+K` unconditionally | Hide `<kbd>Ctrl+K</kbd>` via `@media (hover: none), (pointer: coarse)` and rewrite touch-safe copy | `shell` + `pages` |
| 9 | Phone panels not draggable bottom sheets | `CommandPalette.tsx` is top-aligned modal; `GlossaryTerm.tsx` uses tiny absolute popover; no Contents sheet | Convert phone overlays to draggable bottom sheets with swipe-down dismiss, Escape, focus trap | `shell` |
| 10 | Unit price prints double dollar (`$0.5871 $/oz`) | `sampleData.ts` stores `unit_label: "$/oz"` while components prepend `$` (`$${v.toFixed(4)} ${unit_label}`) | Centralize `formatUnitPrice()` in `src/i18n/format.ts` outputting `$0.5871 /oz` | `i18n` + `pages` |
| 11 | Case File `CLS 0.341` & `"Loading forensic dossier"` in static HTML | `TapeMeasureScrubber.tsx` & `WallOfShameTable.tsx` call `useSearchParams()`, forcing `<Suspense>` loading fallbacks in `out/` | Replace `useSearchParams()` with `useEffect` + `window.history.replaceState`; remove `<Suspense>` wrappers | `pages` |
| 12 | Slow phone `LCP 2.57s` & `1.1 MB` eager ECharts chunk | `EChartBox.tsx` does synchronous `import * as echarts from "echarts"` (`1,106.6 KB` chunk) | Dynamic-import modular `echarts/core` (`LineChart`, `Grid`, `Tooltip`, `Legend`, `CanvasRenderer`) | `pages` |
| 13 | Pointer drags trigger React re-renders + `router.replace` per move | `TapeMeasureScrubber.tsx` calls `selectIndex` -> `router.replace` inside `onPointerMove` | Coalesce visual SVG updates in `rAF` + DOM refs; commit state/URL on step change or `pointerup` | `pages` |
| 14 | No Table of Contents rail or Contents sheet | No `SectionRail` / `rail.ts` implementation exists | Port `SectionRail` (`>= 1180px` tape-measure rail) + `< 1180px` pill & sheet with `READ_LINE = 0.35` | `shell` |
| 15 | Internal env var names exposed on `/history` | `PriceHistoryStatus.tsx` prints `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_API_URL` in UI copy | Replace with calm plain-language status copy with zero env var names | `pages` |
| 16 | No EN/VI bilingual routes, switch, `lang`/`hreflang`, or `Intl` | `layout.tsx` hardcodes `lang="en"`; zero `/vi/` routes or dictionaries | Add `src/i18n/` (`en.json`, `vi.json`, `format.ts`, `routes.ts`), `/vi/` routes, `EN/VI` switch, `vietnamese` subsets | `i18n` + `translator` + `pages` |
| 17 | Missing `#author` section & `manifest.ts` / `site.webmanifest` mismatch | `app/about/page.tsx` has no `#author` card; `build_icons.py` emits `site.webmanifest` while `layout.tsx` links `/manifest.webmanifest` | Add `#author` dossier card (no email) to `/about` & `/vi/about`; align manifest and dynamic `theme-color` | `pages` + `logo` |
