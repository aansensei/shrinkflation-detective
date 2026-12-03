"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { formatUnitPrice } from "@/i18n/format";
import { Icon } from "@/components/Icon";
import { JewellersLoupe } from "@/components/lens/JewellersLoupe";
import { PackageSpecimenSvg } from "@/components/lens/LensShelf";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import type { WallOfShameItem } from "@/lib/types";
import { FICTIONAL_PRODUCTS } from "@/mocks/sampleData";

type Side = "left" | "right";

interface RoundSpec {
  productId: string;
  shrunkSide: Side;
}

const ROUND_SPECS: RoundSpec[] = [
  { productId: "sku-nv-001", shrunkSide: "right" },
  { productId: "sku-hl-002", shrunkSide: "left" },
  { productId: "sku-cf-003", shrunkSide: "right" },
  { productId: "sku-cr-008", shrunkSide: "left" },
];

export function SpotTheShrink() {
  const reducedMotion = useReducedMotion();
  const [roundIdx, setRoundIdx] = useState(0);
  const [pickedSide, setPickedSide] = useState<Side | null>(null);
  const [score, setScore] = useState(0);
  const [completedRounds, setCompletedRounds] = useState(0);

  const stageRef = useRef<HTMLDivElement | null>(null);
  const leftCardRef = useRef<HTMLDivElement | null>(null);
  const rightCardRef = useRef<HTMLDivElement | null>(null);

  const [loupeDiameter, setLoupeDiameter] = useState(144);
  const [loupePos, setLoupePos] = useState<{ x: number; y: number }>({ x: 160, y: 120 });

  const rounds: Array<{ item: WallOfShameItem; shrunkSide: Side }> = ROUND_SPECS.map((spec) => {
    const found =
      FICTIONAL_PRODUCTS.find((p) => p.id === spec.productId) ?? FICTIONAL_PRODUCTS[0];
    return { item: found, shrunkSide: spec.shrunkSide };
  });

  const currentRound = rounds[roundIdx] ?? rounds[0];
  const { item, shrunkSide } = currentRound;
  const isFinished = completedRounds >= rounds.length;

  const measureSideCenter = useCallback((side: Side): { x: number; y: number } | null => {
    const stage = stageRef.current;
    const card = side === "left" ? leftCardRef.current : rightCardRef.current;
    if (!stage || !card) return null;
    const sRect = stage.getBoundingClientRect();
    const cRect = card.getBoundingClientRect();
    return {
      x: cRect.left - sRect.left + cRect.width / 2,
      y: cRect.top - sRect.top + cRect.height * 0.48,
    };
  }, []);

  useEffect(() => {
    const syncLayout = () => {
      setLoupeDiameter(window.innerWidth < 640 ? 116 : 148);
      if (pickedSide !== null) {
        const target = measureSideCenter(shrunkSide);
        if (target) setLoupePos(target);
      } else if (stageRef.current) {
        const rect = stageRef.current.getBoundingClientRect();
        setLoupePos({ x: rect.width / 2, y: rect.height * 0.44 });
      }
    };

    syncLayout();
    window.addEventListener("resize", syncLayout);
    return () => window.removeEventListener("resize", syncLayout);
  }, [measureSideCenter, pickedSide, shrunkSide]);

  const submitChoice = useCallback(
    (side: Side) => {
      if (pickedSide !== null) return;
      setPickedSide(side);
      setCompletedRounds((prev) => prev + 1);
      if (side === shrunkSide) {
        setScore((prev) => prev + 1);
      }
      const target = measureSideCenter(shrunkSide);
      if (target) setLoupePos(target);
    },
    [measureSideCenter, pickedSide, shrunkSide],
  );

  const handleNext = useCallback(() => {
    if (roundIdx + 1 < rounds.length) {
      setRoundIdx((prev) => prev + 1);
      setPickedSide(null);
    } else {
      setRoundIdx(0);
      setPickedSide(null);
      setScore(0);
      setCompletedRounds(0);
    }
  }, [roundIdx, rounds.length]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.closest("[role='dialog']"))
      ) {
        return;
      }

      if (pickedSide === null) {
        if (event.key === "1") {
          event.preventDefault();
          submitChoice("left");
        } else if (event.key === "2") {
          event.preventDefault();
          submitChoice("right");
        }
      } else if (event.key === "Enter" && !target?.closest("a, button")) {
        event.preventDefault();
        handleNext();
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleNext, pickedSide, submitChoice]);

  const sides: Side[] = ["left", "right"];
  const userCorrect = pickedSide !== null && pickedSide === shrunkSide;

  return (
    <section aria-labelledby="spot-heading" className="pb-12">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
            Challenge {roundIdx + 1} of {rounds.length}
          </span>
          <h2
            id="spot-heading"
            className="font-serif mt-1 text-2xl font-medium leading-[30px] text-[var(--ink)]"
          >
            Spot the shrink before the loupe checks
          </h2>
          <p className="mt-1.5 text-sm text-[var(--muted)]">
            Two shelves, same sticker price. Pick which package carries less inside, or press{" "}
            <kbd className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-1.5 py-0.5 text-xs text-[var(--aqua-deep)]">
              1
            </kbd>{" "}
            or{" "}
            <kbd className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-1.5 py-0.5 text-xs text-[var(--aqua-deep)]">
              2
            </kbd>
            .
          </p>
        </div>

        <div className="panel-tint flex items-center gap-3 px-4 py-2">
          <span className="text-xs font-medium uppercase tracking-wider text-[var(--muted)]">
            Score
          </span>
          <span className="num text-lg font-semibold text-[var(--ink)]">
            {score} / {rounds.length}
          </span>
        </div>
      </div>

      <div ref={stageRef} className="relative mt-6">
        <div className="grid grid-cols-2 gap-3 sm:gap-6">
          {sides.map((side, idx) => {
            const isShrunkSide = side === shrunkSide;
            const showReveal = pickedSide !== null && isShrunkSide;
            const isUserPick = pickedSide === side;

            return (
              <div
                key={side}
                ref={side === "left" ? leftCardRef : rightCardRef}
                className={`panel flex flex-col justify-between p-3 sm:p-5 transition-colors ${
                  showReveal
                    ? "border-[var(--aqua-deep)] bg-[var(--surface-2)]"
                    : isUserPick
                      ? "border-[var(--alert)]"
                      : ""
                }`}
              >
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="num font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
                    {side === "left" ? "Left (1)" : "Right (2)"}
                  </span>
                  <span className="num font-medium text-[var(--ink)]">
                    ${item.shelf_price.toFixed(2)}
                  </span>
                </div>

                <p className="mt-2 text-xs font-medium text-[var(--muted)] sm:text-sm">
                  {item.name}
                </p>

                <div className="my-3 flex h-[126px] items-center justify-center">
                  <PackageSpecimenSvg
                    productId={item.id}
                    brand={item.brand}
                    sizeLabel={isShrunkSide ? item.new_size : item.old_size}
                    weightDeltaPct={item.weight_delta_pct}
                    revealed={showReveal}
                    unshrunkSpecimen={!isShrunkSide}
                    subtleClue={true}
                  />
                </div>

                <div className="border-t border-[var(--hairline)] pt-3 text-xs">
                  {showReveal ? (
                    <div className="flex flex-wrap items-baseline justify-between gap-1">
                      <span className="num font-semibold text-[var(--alert)]">
                        {item.old_size} to {item.new_size}
                      </span>
                      <span className="num font-semibold text-[var(--alert)]">
                        +{item.unit_price_inflation_pct.toFixed(2)}% unit
                      </span>
                    </div>
                  ) : (
                    <span className="text-[var(--muted)]">
                      {pickedSide === null
                        ? idx === 0
                          ? "Check weight and fill"
                          : "Compare proportions"
                        : "Original full size"}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        <JewellersLoupe
          x={loupePos.x}
          y={loupePos.y}
          diameter={loupeDiameter}
          activeLabel={item.name}
          interactive={false}
          hidden={pickedSide === null}
          transitionMs={reducedMotion ? 0 : 450}
        />
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => submitChoice("left")}
          disabled={pickedSide !== null}
          className={`btn-flat flex-1 sm:flex-initial ${
            pickedSide === "left" ? "border-[var(--aqua-deep)] bg-[var(--surface-2)]" : ""
          } disabled:cursor-default disabled:opacity-75`}
        >
          <span>Left shrank</span>
          <kbd className="num rounded-[2px] border border-[var(--hairline)] px-1.5 py-0.5 text-[11px] text-[var(--muted)]">
            1
          </kbd>
        </button>
        <button
          type="button"
          onClick={() => submitChoice("right")}
          disabled={pickedSide !== null}
          className={`btn-flat flex-1 sm:flex-initial ${
            pickedSide === "right" ? "border-[var(--aqua-deep)] bg-[var(--surface-2)]" : ""
          } disabled:cursor-default disabled:opacity-75`}
        >
          <span>Right shrank</span>
          <kbd className="num rounded-[2px] border border-[var(--hairline)] px-1.5 py-0.5 text-[11px] text-[var(--muted)]">
            2
          </kbd>
        </button>
      </div>

      {pickedSide !== null ? (
        <div
          role="status"
          className="panel-tint mt-5 flex flex-col justify-between gap-4 p-4 sm:flex-row sm:items-center"
        >
          <div className="min-w-0">
            <p className="text-sm font-semibold text-[var(--ink)]">
              {userCorrect ? "Spotted it." : "Missed that one."} The {shrunkSide} package dropped
              from <span className="num">{item.old_size}</span> to{" "}
              <span className="num">{item.new_size}</span> (
              <span className="num text-[var(--alert)]">
                {item.weight_delta_pct.toFixed(1)}%
              </span>
              ).
            </p>
            <p className="mt-1 text-xs text-[var(--muted)]">
              At the same <span className="num">${item.shelf_price.toFixed(2)}</span> shelf tag,
              unit price jumped to{" "}
              <span className="num font-medium text-[var(--ink)]">
                {formatUnitPrice(item.unit_price_display, item.unit_label, "en")}
              </span>{" "}
              (
              <span className="num font-semibold text-[var(--alert)]">
                +{item.unit_price_inflation_pct.toFixed(2)}%
              </span>
              ).
              {isFinished ? ` Final score: ${score} of ${rounds.length}.` : ""}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <Link href={`/products/${item.id}`} className="btn-flat">
              <span>Inspect case</span>
            </Link>
            <button type="button" onClick={handleNext} className="btn-flat btn-accent">
              <span>{isFinished ? "Play again" : "Next round"}</span>
              <Icon name={isFinished ? "reset" : "arrowRight"} size={16} />
            </button>
          </div>
        </div>
      ) : null}

      <div className="mt-8 flex flex-wrap items-center justify-between gap-4 border-t border-[var(--hairline)] pt-6">
        <p className="text-sm text-[var(--muted)]">
          See how small missing slices add up across 52 weeks of grocery runs.
        </p>
        <a href="#receipt" className="btn-flat btn-accent">
          <span>Print your receipt below</span>
          <Icon name="arrowDown" size={16} />
        </a>
      </div>
    </section>
  );
}
