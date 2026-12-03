interface LostPortionGlyphProps {
  weightDeltaPct: number;
  productName?: string;
}

/**
 * Renders a 32x20 inline SVG package silhouette showing the retained package
 * share against a dashed ghost perimeter and coral vanished slice.
 */
export function LostPortionGlyph({ weightDeltaPct, productName }: LostPortionGlyphProps) {
  const lostPct = weightDeltaPct < 0 ? Math.min(100, Math.abs(weightDeltaPct)) : 0;
  const retainedPct = Math.max(0, 100 - lostPct);

  const boxX = 1.5;
  const boxY = 3;
  const totalWidth = 29;
  const boxHeight = 14;

  // Enforce a minimum 2px sliver when shrinkage is small but non-zero so the loss remains legible.
  const rawLostWidth = (totalWidth * lostPct) / 100;
  const lostWidth = lostPct > 0 ? Math.min(totalWidth, Math.max(2, rawLostWidth)) : 0;
  const retainedWidth = Math.max(0, totalWidth - lostWidth);
  const splitX = boxX + retainedWidth;

  const ariaLabel = productName
    ? `${productName}: ${lostPct.toFixed(1)}% package weight lost, ${retainedPct.toFixed(1)}% retained`
    : `${lostPct.toFixed(1)}% package weight lost, ${retainedPct.toFixed(1)}% retained`;

  return (
    <svg
      width={32}
      height={20}
      viewBox="0 0 32 20"
      role="img"
      aria-label={ariaLabel}
      focusable="false"
      className="shrink-0 overflow-visible"
    >
      <rect
        x={boxX}
        y={boxY}
        width={totalWidth}
        height={boxHeight}
        rx={1.5}
        fill="none"
        stroke="var(--aqua-deep)"
        strokeOpacity={0.6}
        strokeWidth={1}
        strokeDasharray="2 1.5"
      />
      {lostWidth > 0 ? (
        <rect
          x={splitX}
          y={boxY}
          width={lostWidth}
          height={boxHeight}
          rx={1}
          fill="var(--alert-fill)"
          fillOpacity={0.9}
        />
      ) : null}
      {retainedWidth > 0 ? (
        <rect
          x={boxX}
          y={boxY}
          width={retainedWidth}
          height={boxHeight}
          rx={1.5}
          fill="var(--surface-2)"
          stroke="var(--ink)"
          strokeWidth={1.25}
        />
      ) : null}
      {lostWidth > 0 ? (
        <line
          x1={splitX}
          y1={1.5}
          x2={splitX}
          y2={18.5}
          stroke="var(--alert)"
          strokeWidth={1.25}
        />
      ) : null}
    </svg>
  );
}
