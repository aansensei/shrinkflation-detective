"use client";

import { useId } from "react";
import { useI18n } from "@/i18n/context";
import { shrinkFinding, type VerifiedShrinkCase } from "@/lib/verifiedShrinkCases";

// The height encoding represents contents, not measured exterior package dimensions.
export function VerifiedPackageIllustration({ entry, revealed, showEvidence = true, showQuantity = true }: {
  entry: VerifiedShrinkCase; revealed: boolean; showEvidence?: boolean; showQuantity?: boolean;
}) {
  const { locale, formatNumber } = useI18n();
  const uid = useId().replace(/:/g, "");
  const finding = shrinkFinding(entry);
  const loss = -finding.quantityChangePct / 100;
  const specimen = entry.illustration;
  const bounds = {
    chips: { x: 43, y: 18, width: 94, bottom: 130.5 },
    tea: { x: 48, y: 18, width: 85, bottom: 126 },
    spread: { x: 51, y: 19, width: 78, bottom: 127 },
    biscuits: { x: 38, y: 43.5, width: 104, bottom: 117 },
    wipes: { x: 37, y: 45, width: 106, bottom: 118 },
    detergent: { x: 52, y: 17, width: 76, bottom: 126.5 },
  }[specimen];
  const height = bounds.bottom - bounds.y;
  const cut = revealed ? height * loss : 0;
  const productTransform = `translate(0 ${bounds.bottom}) scale(1 ${1 - cut / height}) translate(0 ${-bounds.bottom})`;
  const badgeX = Math.min(121, bounds.x + bounds.width - 25);
  const badgeY = Math.max(4, bounds.y - 14);
  const unitLabel = entry.unit === "count" ? (locale === "vi" ? "đơn vị" : "items") : entry.unit;
  const label = `${revealed ? entry.newQuantity : entry.oldQuantity} ${unitLabel}`;
  const badgeText = `${formatNumber(finding.quantityChangePct, { maximumFractionDigits: 2 })}%`;
  const ink = "var(--ink)";
  return <svg viewBox="0 0 180 150" aria-hidden="true" className="mx-auto h-full max-h-[146px] w-full max-w-[210px]">
    <defs>
      <pattern id={`loss-${uid}`} width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect width="5" height="5" fill="#FBE3DF" />
        <line x1="0" y1="0" x2="0" y2="5" stroke="#D65B57" strokeWidth="1.4" />
      </pattern>
    </defs>
    <ellipse cx="90" cy="137" rx="49" ry="4" fill={ink} opacity="0.09" />
    {revealed && showEvidence && <>
      <rect data-contents-bounds="true" x={bounds.x} y={bounds.y} width={bounds.width} height={height} rx="3" fill="none" stroke="var(--aqua-deep)" strokeDasharray="4 3" opacity="0.65" />
      <rect x={bounds.x} y={bounds.y} width={bounds.width} height={cut} fill={`url(#loss-${uid})`} stroke="#D65B57" data-loss-region="true" />
    </>}
    <g transform={productTransform}
      stroke={ink} strokeWidth="1.4" strokeLinejoin="round">
      {specimen === "chips" && <g>
        <path d="M51 18 L130 18 L137 127 Q90 134 43 127 Z" fill="#F5DECE" />
        <path d="M51 25 H130 M49 31 H132 M44 120 H136" fill="none" stroke="#B27851" />
        <path d="M51 34 L129 34 L132 110 L47 110 Z" fill="#B9553D" stroke="none" opacity="0.85" />
        <path d="M70 64 L59 92 L91 87 Z M105 76 L83 102 L119 104 Z" fill="#E5B054" stroke="#A66D2B" />
        <path d="M66 87 L76 82 M97 96 L104 92" stroke="#F9D98B" />
        <rect x="56" y="42" width="69" height="18" rx="2" fill="#FFF8ED" stroke="none" />
      </g>}
      {specimen === "tea" && <g>
        <path d="M48 26 L113 18 L133 30 L133 126 L48 126 Z" fill="#E3EFDC" />
        <path d="M113 18 V115 L133 126 V30 Z" fill="#B7D0A5" />
        <path d="M48 26 H113 V126 M48 41 H113" fill="none" stroke="#648664" />
        <path d="M65 68 Q72 48 88 55 Q90 72 65 68 M83 81 Q101 66 104 83 Q95 96 83 81" fill="#69945C" stroke="#507246" />
        <path d="M60 108 Q65 94 78 101 L83 110 M84 109 Q91 97 101 103" fill="none" stroke="#507246" />
        <rect x="54" y="31" width="53" height="19" rx="2" fill="#FAF9E9" stroke="none" />
      </g>}
      {specimen === "spread" && <g>
        <rect x="55" y="29" width="70" height="98" rx="11" fill="#EEE1CD" />
        <rect x="51" y="19" width="78" height="17" rx="4" fill="#703D35" />
        <path d="M57 23 H124 M57 28 H124" stroke="#A57766" />
        <rect x="61" y="48" width="58" height="59" rx="4" fill="#B65C48" stroke="#994735" />
        <ellipse cx="90" cy="91" rx="19" ry="7" fill="#E8D1A7" />
        <path d="M74 90 Q90 77 106 90 M98 84 L110 69" fill="none" stroke="#633E2D" strokeWidth="3" />
        <path d="M69 114 Q86 111 111 115" fill="none" stroke="#B19874" />
      </g>}
      {specimen === "biscuits" && <g>
        <path d="M38 48 Q90 39 142 48 L142 112 Q90 122 38 112 Z" fill="#E8C69D" />
        <path d="M43 49 V112 M137 49 V112" stroke="#AC7249" strokeDasharray="3 2" />
        <rect x="48" y="54" width="84" height="20" rx="3" fill="#9E4439" stroke="none" />
        {[0, 1, 2].map(index => <g key={index}>
          <circle cx={62 + index * 28} cy="94" r="13" fill="#D1A05A" stroke="#A77C45" />
          <path d={`M${57 + index * 28} 90 h2 m4 0 h2 m-8 6 h2 m4 0 h2`} stroke="#966E3E" />
        </g>)}
      </g>}
      {specimen === "wipes" && <g>
        <path d="M37 51 Q90 39 143 51 L143 112 Q91 124 37 112 Z" fill="#D8EBE6" />
        <path d="M43 52 V111 M137 52 V111" stroke="#88B5AC" strokeDasharray="2 2" />
        <path d="M51 97 Q79 91 128 101" fill="none" stroke="#8EB9AE" />
        <rect x="60" y="57" width="60" height="37" rx="12" fill="#F6F9ED" stroke="#91B4A2" />
        <path d="M71 87 Q90 76 110 87" fill="none" stroke="#91B4A2" />
        <path d="M77 51 Q86 35 99 42 L107 57" fill="#FFFDF5" />
      </g>}
      {specimen === "detergent" && <g>
        <rect x="76" y="17" width="29" height="15" rx="2" fill="#284A43" />
        <path d="M76 32 H105 L108 42 L128 54 L124 123 Q90 130 56 123 L52 54 L73 42 Z" fill="#C8E3DC" />
        <path d="M59 100 L121 100 L120 118 Q90 123 60 118 Z" fill="#4C9D8A" stroke="none" opacity="0.75" />
        <path d="M56 59 L62 113 M124 59 L118 113 M59 54 H121" fill="none" stroke="#86B3A6" />
        <rect x="61" y="62" width="58" height="35" rx="2" fill="#F6F5DF" stroke="#83A694" />
        <path d="M73 90 L78 85 L84 90 L90 85 L97 90 L104 85" stroke="#57937F" fill="none" />
      </g>}
    </g>
    <text x="90" y={specimen === "wipes" ? 77 : specimen === "spread" ? 66 : specimen === "detergent" ? 76 : specimen === "biscuits" ? 67 : 52}
      transform={productTransform}
      textAnchor="middle" fill={specimen === "spread" || specimen === "biscuits" ? "#FFF8EF" : ink}
      fontSize="8.5" fontWeight="600" fontFamily="var(--font-mono), monospace">{entry.brand.toUpperCase()}</text>
    {showQuantity && <text x="90" y="147" textAnchor="middle" fontSize="8" fill="var(--muted)" fontFamily="var(--font-mono), monospace">{label}</text>}
    {revealed && showEvidence && <g>
      <rect x={badgeX} y={badgeY} width="51" height="18" rx="3" fill="var(--surface)" stroke="#D65B57" />
      <text x={badgeX + 25.5} y={badgeY + 12} textAnchor="middle" fill="#BD4E46" fontSize="9" fontWeight="600"
        fontFamily="var(--font-mono), monospace">{badgeText}</text>
    </g>}
  </svg>;
}
