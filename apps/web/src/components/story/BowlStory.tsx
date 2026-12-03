"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Icon } from "@/components/Icon";
import { useReducedMotion } from "@/hooks/useReducedMotion";

const PRICE_START = 55000;
const PRICE_END = 70000;
const PLAY_DURATION_MS = 680;

interface SeafoodPiece {
  id: string;
  kind: "shrimp" | "squid-ring" | "squid-cut";
  x: number;
  y: number;
  rotate: number;
  scale: number;
  fadeStart: number;
  fadeEnd: number;
}

const SEAFOOD_PIECES: SeafoodPiece[] = [
  { id: "shrimp-1", kind: "shrimp", x: 158, y: 142, rotate: -28, scale: 1.0, fadeStart: 2, fadeEnd: 2 },
  { id: "shrimp-2", kind: "shrimp", x: 254, y: 204, rotate: 142, scale: 0.94, fadeStart: 2, fadeEnd: 2 },
  { id: "shrimp-3", kind: "shrimp", x: 238, y: 126, rotate: 52, scale: 0.96, fadeStart: 0.08, fadeEnd: 0.34 },
  { id: "shrimp-4", kind: "shrimp", x: 146, y: 208, rotate: -115, scale: 0.92, fadeStart: 0.26, fadeEnd: 0.52 },
  { id: "shrimp-5", kind: "shrimp", x: 206, y: 172, rotate: 18, scale: 0.95, fadeStart: 0.44, fadeEnd: 0.72 },
  { id: "shrimp-6", kind: "shrimp", x: 196, y: 232, rotate: -64, scale: 0.88, fadeStart: 0.62, fadeEnd: 0.90 },
  { id: "squid-1", kind: "squid-ring", x: 204, y: 128, rotate: 12, scale: 1.0, fadeStart: 2, fadeEnd: 2 },
  { id: "squid-2", kind: "squid-cut", x: 168, y: 182, rotate: 34, scale: 0.95, fadeStart: 2, fadeEnd: 2 },
  { id: "squid-3", kind: "squid-cut", x: 256, y: 162, rotate: -42, scale: 1.0, fadeStart: 0.14, fadeEnd: 0.40 },
  { id: "squid-4", kind: "squid-ring", x: 218, y: 216, rotate: -15, scale: 0.96, fadeStart: 0.34, fadeEnd: 0.62 },
  { id: "squid-5", kind: "squid-cut", x: 144, y: 168, rotate: 76, scale: 0.92, fadeStart: 0.52, fadeEnd: 0.80 },
  { id: "squid-6", kind: "squid-ring", x: 184, y: 156, rotate: 28, scale: 0.90, fadeStart: 0.70, fadeEnd: 0.95 },
];

const NOODLE_PATHS = [
  "M125 170 C140 132, 185 118, 222 132 C258 145, 290 134, 295 172",
  "M122 182 C152 150, 178 198, 214 176 C248 156, 272 194, 296 182",
  "M132 198 C164 226, 206 196, 240 218 C266 234, 282 212, 290 194",
  "M138 152 C170 136, 198 164, 232 146 C262 130, 278 154, 286 164",
  "M148 214 C178 238, 234 236, 268 214",
  "M134 172 C160 190, 192 146, 228 162 C256 174, 272 156, 284 178",
  "M152 138 C184 124, 224 126, 262 142",
  "M142 192 C176 176, 208 216, 246 196 C268 186, 280 202, 286 190",
  "M162 162 C188 148, 212 186, 242 168",
  "M156 204 C188 220, 222 188, 256 206",
];

function computePieceOpacity(progress: number, piece: SeafoodPiece): number {
  if (piece.fadeStart > 1) return 1;
  if (progress <= piece.fadeStart) return 1;
  if (progress >= piece.fadeEnd) return 0;
  return 1 - (progress - piece.fadeStart) / (piece.fadeEnd - piece.fadeStart);
}

function formatVnd(amount: number): string {
  return `${Math.round(amount).toLocaleString("en-US")} VND`;
}

function syncBowlUrl(pct: number): void {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  if (pct <= 0) {
    url.searchParams.delete("bowl");
  } else {
    url.searchParams.set("bowl", String(pct));
  }
  window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
}

export function BowlStory() {
  const reducedMotion = useReducedMotion();
  const [progress, setProgress] = useState(0);
  const [playing, setPlaying] = useState(false);
  const rafRef = useRef<number | null>(null);
  const progressRef = useRef(0);
  progressRef.current = progress;

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const raw = params.get("bowl");
    if (!raw) return;
    if (raw === "today") {
      setProgress(1);
      return;
    }
    const parsed = Number(raw);
    if (Number.isFinite(parsed)) {
      const clamped = Math.min(100, Math.max(0, parsed));
      setProgress(clamped / 100);
    }
  }, []);

  useEffect(() => {
    if (!playing) return;
    if (reducedMotion) {
      const next = progressRef.current >= 0.99 ? 0 : 1;
      setProgress(next);
      syncBowlUrl(Math.round(next * 100));
      setPlaying(false);
      return;
    }

    const startVal = progressRef.current >= 0.98 ? 0 : progressRef.current;
    const distance = Math.max(0.05, 1 - startVal);
    const duration = Math.round(PLAY_DURATION_MS * distance);
    const startTime = performance.now();

    const tick = (now: number) => {
      const elapsed = now - startTime;
      const ratio = Math.min(1, elapsed / Math.max(1, duration));
      const eased = 1 - (1 - ratio) ** 3;
      const next = startVal + (1 - startVal) * eased;
      setProgress(next);
      if (ratio < 1) {
        rafRef.current = requestAnimationFrame(tick);
      } else {
        setProgress(1);
        syncBowlUrl(100);
        setPlaying(false);
      }
    };

    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    };
  }, [playing, reducedMotion]);

  function stopPlayback() {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    setPlaying(false);
  }

  function jumpTo(target: number) {
    stopPlayback();
    if (reducedMotion || Math.abs(target - progress) < 0.01) {
      setProgress(target);
      syncBowlUrl(Math.round(target * 100));
      return;
    }
    const from = progress;
    const start = performance.now();
    const duration = 480;
    const step = (now: number) => {
      const ratio = Math.min(1, (now - start) / duration);
      const eased = 1 - (1 - ratio) ** 3;
      setProgress(from + (target - from) * eased);
      if (ratio < 1) {
        rafRef.current = requestAnimationFrame(step);
      } else {
        setProgress(target);
        syncBowlUrl(Math.round(target * 100));
      }
    };
    rafRef.current = requestAnimationFrame(step);
  }

  function handleRangeChange(nextPct: number) {
    stopPlayback();
    const clamped = Math.min(100, Math.max(0, nextPct));
    setProgress(clamped / 100);
    syncBowlUrl(clamped);
  }

  const rawPrice = PRICE_START + (PRICE_END - PRICE_START) * progress;
  const roundedPrice = Math.round(rawPrice / 500) * 500;
  const priceRisePct = Math.round(((roundedPrice - PRICE_START) / PRICE_START) * 100);
  const pctInt = Math.round(progress * 100);

  const eraLabel =
    progress < 0.25 ? "Earlier" : progress > 0.78 ? "Today" : "In between";
  const seafoodNote =
    progress < 0.25
      ? "Full of shrimp and squid"
      : progress > 0.78
        ? "Noticeably thinner seafood"
        : "Shrimp and squid thinning out";

  return (
    <section id="story" aria-labelledby="bowl-story-heading" className="pb-10 sm:pb-16">
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1.02fr)_minmax(0,0.98fr)] lg:items-center lg:gap-x-12 lg:gap-y-6">
        <div className="min-w-0 lg:col-start-1 lg:row-start-1 lg:self-end">
          <div className="inline-flex items-center gap-2 rounded-full border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-3 py-1 text-xs font-medium text-[var(--aqua-deep)]">
            <Icon name="eye" size={14} />
            <span>Real observation, illustrated</span>
          </div>

          <h1
            id="bowl-story-heading"
            className="font-serif mt-3 text-[26px] font-semibold leading-[30px] tracking-[-0.025em] text-[var(--ink)] sm:mt-4 sm:text-[40px] sm:leading-[44px]"
          >
            Same craving. 27% more money. Less in the bowl.
          </h1>

          <p className="mt-2.5 max-w-[54ch] text-sm leading-5 text-[var(--muted)] sm:mt-4 sm:text-base sm:leading-6">
            In Ho Chi Minh City, a familiar plate of crispy stir-fried seafood noodles climbed from{" "}
            <span className="num font-medium text-[var(--ink)]">55,000 VND</span> to{" "}
            <span className="num font-medium text-[var(--ink)]">70,000 VND</span>. The bowl stayed
            the same width, yet the shrimp and squid quietly thinned out.
          </p>
        </div>

        <div className="min-w-0 lg:col-start-2 lg:row-span-2 lg:row-start-1">
          <figure className="panel relative overflow-hidden p-2.5 sm:p-5">
            <svg
              viewBox="0 0 420 356"
              className="mx-auto block h-auto max-h-[210px] w-auto max-w-full sm:max-h-none sm:w-full sm:max-w-[440px]"
              role="img"
              aria-label={`Overhead illustration of crispy stir-fried seafood noodles: ${eraLabel}, ${formatVnd(roundedPrice)}, ${seafoodNote}`}
            >
              <defs>
                <radialGradient id="bowl-rim-grad" cx="45%" cy="40%" r="60%">
                  <stop offset="0%" stopColor="#FFFFFF" />
                  <stop offset="72%" stopColor="#E6F2EE" />
                  <stop offset="100%" stopColor="#C4DBD5" />
                </radialGradient>
                <radialGradient id="bowl-well-grad" cx="50%" cy="46%" r="55%">
                  <stop offset="0%" stopColor="#FBFDFC" />
                  <stop offset="75%" stopColor="#EAF4F1" />
                  <stop offset="100%" stopColor="#CFE3DD" />
                </radialGradient>
                <radialGradient id="sauce-pool-grad" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stopColor="#7C441E" />
                  <stop offset="70%" stopColor="#5E3114" />
                  <stop offset="100%" stopColor="#5E3114" stopOpacity="0" />
                </radialGradient>
                <linearGradient id="shrimp-grad" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#FF977D" />
                  <stop offset="60%" stopColor="#EE6A4F" />
                  <stop offset="100%" stopColor="#C94B33" />
                </linearGradient>
                <linearGradient id="chopstick-grad" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#8E5F3E" />
                  <stop offset="100%" stopColor="#5C3B24" />
                </linearGradient>
              </defs>

              <rect
                x="14"
                y="14"
                width="392"
                height="328"
                rx="4"
                fill="var(--surface-2)"
                stroke="var(--hairline)"
                strokeWidth="1"
              />

              <path
                d="M28 40 L28 28 L40 28 M380 28 L392 28 L392 40 M28 316 L28 328 L40 328 M380 328 L392 328 L392 316"
                fill="none"
                stroke="var(--aqua-deep)"
                strokeWidth="1.25"
                opacity="0.6"
              />

              <g opacity="0.92">
                <polygon
                  points="318,22 332,20 388,154 382,158"
                  fill="url(#chopstick-grad)"
                />
                <polygon
                  points="338,16 352,15 398,144 391,147"
                  fill="url(#chopstick-grad)"
                />
                <rect
                  x="336"
                  y="44"
                  width="34"
                  height="10"
                  rx="2"
                  transform="rotate(-14 353 49)"
                  fill="var(--surface)"
                  stroke="var(--aqua-deep)"
                  strokeWidth="1"
                />
              </g>

              <ellipse cx="212" cy="188" rx="134" ry="126" fill="#0B1F1C" opacity="0.10" />

              <circle
                cx="206"
                cy="180"
                r="128"
                fill="url(#bowl-rim-grad)"
                stroke="#29524B"
                strokeWidth="1.5"
              />
              <circle
                cx="206"
                cy="180"
                r="116"
                fill="none"
                stroke="#0A6F63"
                strokeWidth="0.9"
                opacity="0.35"
              />
              <circle
                cx="206"
                cy="180"
                r="108"
                fill="url(#bowl-well-grad)"
                stroke="#8BB3AA"
                strokeWidth="1"
              />
              <path
                d="M110 124 A112 112 0 0 1 258 76"
                fill="none"
                stroke="#FFFFFF"
                strokeWidth="3"
                strokeLinecap="round"
                opacity="0.65"
              />

              <ellipse cx="206" cy="182" rx="86" ry="78" fill="url(#sauce-pool-grad)" opacity="0.82" />

              <g fill="none" strokeLinecap="round">
                {NOODLE_PATHS.map((d, idx) => (
                  <path
                    key={`noodle-base-${idx}`}
                    d={d}
                    stroke={idx % 2 === 0 ? "#D89A31" : "#BA7B1D"}
                    strokeWidth={idx % 3 === 0 ? 7.5 : 6}
                    opacity="0.94"
                  />
                ))}
                {NOODLE_PATHS.map((d, idx) => (
                  <path
                    key={`noodle-hi-${idx}`}
                    d={d}
                    stroke="#F4CF74"
                    strokeWidth={2.2}
                    strokeDasharray={idx % 2 === 0 ? "18 9" : "12 7"}
                    opacity="0.88"
                  />
                ))}
                <path
                  d="M150 156 C168 144, 198 168, 224 148 C246 132, 268 158, 274 174"
                  stroke="#945414"
                  strokeWidth="3.2"
                  opacity="0.7"
                />
                <path
                  d="M144 198 C170 218, 212 198, 248 214"
                  stroke="#945414"
                  strokeWidth="3"
                  opacity="0.65"
                />
              </g>

              <g>
                <g transform="translate(132 132) rotate(-25)">
                  <path d="M0 16 C4 0, 22 -4, 30 12 C22 22, 8 22, 0 16 Z" fill="#3B8C52" />
                  <path d="M2 15 C12 12, 20 12, 26 12" stroke="#D5EFC5" strokeWidth="2.2" fill="none" />
                </g>
                <g transform="translate(258 210) rotate(138)">
                  <path d="M0 15 C5 -2, 24 -3, 30 12 C20 22, 8 20, 0 15 Z" fill="#469D5E" />
                  <path d="M2 14 C12 11, 20 11, 26 11" stroke="#D5EFC5" strokeWidth="2" fill="none" />
                </g>
                <g transform="translate(272 148) rotate(32)">
                  <rect x="0" y="0" width="16" height="4" rx="2" fill="#E36E38" />
                </g>
                <g transform="translate(128 192) rotate(-18)">
                  <rect x="0" y="0" width="15" height="3.8" rx="2" fill="#E36E38" />
                </g>
                <circle cx="192" cy="148" r="3.4" fill="none" stroke="#4FAF68" strokeWidth="2" />
                <circle cx="236" cy="186" r="3.2" fill="none" stroke="#4FAF68" strokeWidth="2" />
                <circle cx="172" cy="210" r="3.2" fill="none" stroke="#4FAF68" strokeWidth="2" />
              </g>

              {SEAFOOD_PIECES.map((piece) => {
                const opacity = computePieceOpacity(progress, piece);
                const shrinkScale = piece.scale * (0.86 + 0.14 * opacity);
                if (piece.kind === "shrimp") {
                  return (
                    <g
                      key={piece.id}
                      transform={`translate(${piece.x} ${piece.y}) rotate(${piece.rotate}) scale(${shrinkScale})`}
                      opacity={opacity}
                    >
                      <path
                        d="M-14 -4 C-16 -14, -2 -18, 8 -12 C17 -6, 18 8, 9 14 C4 10, 4 2, 1 -2 C-3 -7, -10 -4, -14 -4 Z"
                        fill="url(#shrimp-grad)"
                        stroke="#9C3421"
                        strokeWidth="1"
                      />
                      <path
                        d="M-12 -3 L-20 -9 L-16 -1 L-21 4 L-11 0 Z"
                        fill="#F07358"
                        stroke="#9C3421"
                        strokeWidth="0.9"
                      />
                      <path
                        d="M-5 -12 C-2 -9, -1 -6, -2 -4 M4 -11 C6 -7, 6 -4, 4 -1 M11 -3 C11 1, 9 4, 7 6"
                        stroke="#FFE6DC"
                        strokeWidth="1.2"
                        strokeLinecap="round"
                        fill="none"
                      />
                    </g>
                  );
                }
                if (piece.kind === "squid-ring") {
                  return (
                    <g
                      key={piece.id}
                      transform={`translate(${piece.x} ${piece.y}) rotate(${piece.rotate}) scale(${shrinkScale})`}
                      opacity={opacity}
                    >
                      <ellipse
                        cx="0"
                        cy="0"
                        rx="12"
                        ry="9.5"
                        fill="#FAF5EC"
                        stroke="#C2B19B"
                        strokeWidth="1.2"
                      />
                      <ellipse
                        cx="0"
                        cy="0"
                        rx="5.5"
                        ry="4"
                        fill="#78421D"
                        stroke="#C2B19B"
                        strokeWidth="1"
                      />
                    </g>
                  );
                }
                return (
                  <g
                    key={piece.id}
                    transform={`translate(${piece.x} ${piece.y}) rotate(${piece.rotate}) scale(${shrinkScale})`}
                    opacity={opacity}
                  >
                    <path
                      d="M-12 -7 C-4 -11, 8 -10, 14 -3 C12 5, 4 10, -8 8 C-14 4, -15 -2, -12 -7 Z"
                      fill="#F9F2E7"
                      stroke="#BEA991"
                      strokeWidth="1.1"
                    />
                    <path
                      d="M-8 -5 L6 5 M-2 -7 L10 2 M-9 2 L2 -6 M-3 6 L8 -3"
                      stroke="#D3BEAA"
                      strokeWidth="0.9"
                    />
                  </g>
                );
              })}

              <g transform="translate(24 274)">
                <rect
                  x="0"
                  y="0"
                  width="156"
                  height="52"
                  rx="3"
                  fill="var(--surface)"
                  stroke="var(--hairline-strong)"
                  strokeWidth="1"
                />
                <text
                  x="10"
                  y="18"
                  fill="var(--muted)"
                  fontSize="10"
                  fontFamily="var(--font-mono), monospace"
                >
                  HCMC STIR-FRIED NOODLES
                </text>
                <text
                  x="10"
                  y="39"
                  fill="var(--ink)"
                  fontSize="15"
                  fontWeight="600"
                  fontFamily="var(--font-mono), monospace"
                >
                  {formatVnd(roundedPrice)}
                </text>
                <text
                  x="146"
                  y="39"
                  textAnchor="end"
                  fill={priceRisePct > 0 ? "var(--alert)" : "var(--aqua-deep)"}
                  fontSize="12"
                  fontWeight="600"
                  fontFamily="var(--font-mono), monospace"
                >
                  +{priceRisePct}%
                </text>
              </g>

              <g transform="translate(272 288)">
                <rect
                  x="0"
                  y="0"
                  width="120"
                  height="38"
                  rx="3"
                  fill="var(--surface)"
                  stroke="var(--hairline)"
                  strokeWidth="1"
                />
                <text
                  x="10"
                  y="15"
                  fill="var(--muted)"
                  fontSize="9.5"
                  fontFamily="var(--font-mono), monospace"
                >
                  SEAFOOD OBSERVED
                </text>
                <text
                  x="10"
                  y="29"
                  fill={progress > 0.7 ? "var(--alert)" : "var(--aqua-deep)"}
                  fontSize="10.5"
                  fontWeight="600"
                  fontFamily="var(--font-sans), sans-serif"
                >
                  {progress < 0.25 ? "Abundant" : progress > 0.78 ? "Thinned out" : "Thinning"}
                </text>
              </g>
            </svg>
            <figcaption className="mt-1.5 px-1 text-center text-xs text-[var(--muted)]">
              Illustrated from the author&apos;s recurring street-noodle observation in Ho Chi Minh
              City. Seafood change is qualitative; only the menu price jump (+27%) was recorded.
            </figcaption>
          </figure>
        </div>

        <div className="min-w-0 lg:col-start-1 lg:row-start-2 lg:self-start">
          <div className="panel p-3.5 sm:p-5">
            <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-[var(--hairline)] pb-2.5 sm:pb-3">
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-[var(--aqua-deep)]">
                  {eraLabel}
                </p>
                <p className="mt-0.5 text-sm font-medium text-[var(--ink)]">{seafoodNote}</p>
              </div>

              <div className="flex items-baseline gap-2.5">
                <span className="num text-lg font-semibold text-[var(--ink)] sm:text-2xl">
                  {formatVnd(roundedPrice)}
                </span>
                <span
                  className={`num rounded-[2px] border px-2 py-0.5 text-xs font-semibold ${
                    priceRisePct > 0
                      ? "border-[var(--alert)] bg-[var(--surface-2)] text-[var(--alert)]"
                      : "border-[var(--hairline)] bg-[var(--surface-2)] text-[var(--aqua-deep)]"
                  }`}
                >
                  +{priceRisePct}%
                </span>
              </div>
            </div>

            <div className="mt-3">
              <div className="flex items-center justify-between text-xs text-[var(--muted)]">
                <span className="num">55,000 VND</span>
                <span>Drag timeline</span>
                <span className="num">70,000 VND</span>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                step={1}
                value={pctInt}
                onChange={(e) => handleRangeChange(Number(e.target.value))}
                aria-label="Timeline from Earlier (55,000 VND) to Today (70,000 VND)"
                aria-valuetext={`${eraLabel}, ${formatVnd(roundedPrice)}, ${seafoodNote}`}
                className="block h-11 w-full cursor-pointer bg-transparent accent-[var(--aqua-deep)]"
              />
            </div>

            <div className="mt-1 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => jumpTo(0)}
                aria-pressed={progress < 0.15}
                className={`btn-flat ${
                  progress < 0.15 ? "border-[var(--aqua-deep)] bg-[var(--surface-2)]" : ""
                }`}
              >
                <span>Earlier</span>
              </button>
              <button
                type="button"
                onClick={() => jumpTo(1)}
                aria-pressed={progress > 0.85}
                className={`btn-flat ${
                  progress > 0.85 ? "border-[var(--aqua-deep)] bg-[var(--surface-2)]" : ""
                }`}
              >
                <span>Today</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  if (playing) {
                    stopPlayback();
                  } else {
                    setPlaying(true);
                  }
                }}
                className="btn-flat ml-auto"
                aria-label={playing ? "Pause bowl timeline" : "Play bowl timeline"}
              >
                <Icon name={playing ? "pause" : "play"} size={16} />
                <span>{playing ? "Pause" : "Play"}</span>
              </button>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-3 sm:mt-6">
            <a href="#shelf" className="btn-flat btn-accent">
              <span>Inspect the grocery shelf</span>
              <Icon name="arrowDown" size={16} />
            </a>
            <Link href="/wall" className="btn-flat">
              <span>Skip to Wall of Shame</span>
              <Icon name="arrowRight" size={16} />
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}
