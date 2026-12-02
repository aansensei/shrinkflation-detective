# Brand Identity and Logo Guidelines

## Selected Concept

Three original geometric concepts were explored in `brand/concepts/`:

1. `concept-1-fedora-a.svg`: Geometric detective fedora resting above a capital A.
2. `concept-2-lens-a.svg` **(Selected)**: Magnifying lens ring and diagonal handle enclosing a bold capital A whose crossbar doubles as the lens horizon glint.
3. `concept-3-collar-a.svg`: Upturned trench coat collar chevrons framing a capital A.

**Selection rationale:** Concept 2 keeps the capital A unmistakably legible down to 16px while pairing it with a clear detective lens silhouette built from flat geometric primitives. Its three-color Aquamarine palette (`#7FFFD4`, `#070B0C`, `#F0FDF9`) holds contrast on both dark and light surfaces without gradients or fine detail loss.

## Clear Space and Minimum Sizes

- **Clear space:** Maintain a minimum clear zone equal to 25 percent of the symbol height around all sides of the symbol and lockups.
- **Minimum size (symbol):** 16px by 16px digital (use `symbol-16.svg` or `favicon-16x16.png` optical variants).
- **Minimum size (horizontal lockup):** 140px wide digital. Default desktop header slot is `160px x 32px`; switch to the symbol alone below `480px` viewport width.
- **Aspect ratio:** Never stretch or distort. Always render with `object-fit: contain`.

## Regenerating Assets

Run `python3 brand/build_icons.py` from the repository root to regenerate all SVGs, PNG favicons, `favicon.ico`, `site.webmanifest`, `browserconfig.xml`, and `og-image.png`. Open `brand/preview.html` in a browser to inspect every size on dark and light backgrounds at 1x and 4x.
