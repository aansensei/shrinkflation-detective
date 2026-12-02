# ADR-002: Single Icon Family (Lucide)

- **Status:** Accepted
- **Date:** 2026-12-02

## Context

The UI requires crisp, technical icons with uniform stroke weight, zero emoji or Unicode pictographs, and tree-shaken SVG imports for Next.js.

## Decision

Adopt **Lucide** (`lucide-react`, pinned at `1.86.0`) as the sole icon family across the entire web application, wrapped in a single typed `<Icon />` component (`apps/web/src/components/Icon.tsx`) with a fixed name map, fixed stroke width (`1.75`), and fixed sizes (`16`, `20`, `24`).

## Rationale

- Verified actively maintained on npm (`1.86.0`, published December 2026).
- MIT-licensed, tree-shakeable React SVG components with `currentColor` inheritance.
- Clean geometric stroke aesthetic aligns with the sharp 1px dark terminal interface and shadcn/ui defaults.

## Consequences

- No Font Awesome, Material Icons, icon fonts, or mixed icon packs are permitted.
- `scripts/check_no_emoji.mjs` enforces the zero-emoji policy in CI.
