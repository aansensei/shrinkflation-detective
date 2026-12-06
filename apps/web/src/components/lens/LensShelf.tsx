"use client";

import { useI18n } from "@/i18n/context";

import { useCallback, useEffect, useRef, useState } from "react";
import { LocalizedLink as Link } from "@/i18n/LocalizedLink";
import { useRouter } from "next/navigation";
import { formatUnitPrice } from "@/i18n/format";
import { Icon } from "@/components/Icon";
import { PackageSpecimenSvg } from "@/components/lens/PackageSpecimenSvg";
import { JewellersLoupe } from "@/components/lens/JewellersLoupe";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import type { WallOfShameItem } from "@/lib/types";
import { FICTIONAL_PRODUCTS } from "@/mocks/sampleData";

export { PackageSpecimenSvg } from "@/components/lens/PackageSpecimenSvg";

const FEATURED_SHELF_IDS = [
  "sku-nv-001",
  "sku-hl-002",
  "sku-cf-003",
  "sku-br-004",
  "sku-sr-006",
  "sku-cr-008",
];

interface LensShelfProps {
  items?: WallOfShameItem[];
}

export function LensShelf({ items }: LensShelfProps) {
  const { t: translate, locale, href: localize, formatUsd, formatPercent } = useI18n();
  const router = useRouter();
  const reducedMotion = useReducedMotion();

  const sourceItems = items && items.length > 0 ? items : FICTIONAL_PRODUCTS;
  const shelfProducts = FEATURED_SHELF_IDS.map((id) =>
    sourceItems.find((item) => item.id === id),
  ).filter((item): item is WallOfShameItem => Boolean(item));
  const displayProducts =
    shelfProducts.length === 6 ? shelfProducts : sourceItems.slice(0, 6);

  const shelfRef = useRef<HTMLDivElement | null>(null);
  const cardRefs = useRef<Array<HTMLDivElement | null>>([]);
  const snapRafRef = useRef<number | null>(null);

  const [inspectAll, setInspectAll] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [snappedIndex, setSnappedIndex] = useState<number | null>(0);
  const [lensDiameter, setLensDiameter] = useState(184);
  const [lensPos, setLensPos] = useState<{ x: number; y: number }>({ x: 160, y: 132 });
  const lensPosRef = useRef(lensPos);
  lensPosRef.current = lensPos;

  const getCardCenter = useCallback((index: number): { x: number; y: number } | null => {
    const container = shelfRef.current;
    const card = cardRefs.current[index];
    if (!container || !card) return null;
    const cRect = container.getBoundingClientRect();
    const cardRect = card.getBoundingClientRect();
    return {
      x: cardRect.left - cRect.left + cardRect.width / 2,
      y: cardRect.top - cRect.top + cardRect.height / 2,
    };
  }, []);

  const cancelSnapTween = useCallback(() => {
    if (snapRafRef.current !== null) {
      cancelAnimationFrame(snapRafRef.current);
      snapRafRef.current = null;
    }
  }, []);

  const snapToCard = useCallback(
    (index: number) => {
      const clampedIdx = Math.max(0, Math.min(displayProducts.length - 1, index));
      const target = getCardCenter(clampedIdx);
      if (!target) return;
      setSnappedIndex(clampedIdx);
      cancelSnapTween();

      if (reducedMotion) {
        setLensPos(target);
        return;
      }

      const start = lensPosRef.current;
      const startTime = performance.now();
      const duration = 460;

      const step = (now: number) => {
        const ratio = Math.min(1, (now - startTime) / duration);
        const eased = 1 - (1 - ratio) ** 3;
        setLensPos({
          x: start.x + (target.x - start.x) * eased,
          y: start.y + (target.y - start.y) * eased,
        });
        if (ratio < 1) {
          snapRafRef.current = requestAnimationFrame(step);
        } else {
          snapRafRef.current = null;
          setLensPos(target);
        }
      };

      snapRafRef.current = requestAnimationFrame(step);
    },
    [cancelSnapTween, displayProducts.length, getCardCenter, reducedMotion],
  );

  useEffect(() => {
    const updateSize = () => {
      const mobile = window.innerWidth < 640;
      setLensDiameter(mobile ? 108 : 184);
      if (snappedIndex !== null) {
        const center = getCardCenter(snappedIndex);
        if (center) setLensPos(center);
      } else if (shelfRef.current) {
        const rect = shelfRef.current.getBoundingClientRect();
        setLensPos((prev) => ({
          x: Math.min(Math.max(prev.x, 48), Math.max(48, rect.width - 48)),
          y: Math.min(Math.max(prev.y, 48), Math.max(48, rect.height - 48)),
        }));
      }
    };

    updateSize();
    const observer =
      typeof ResizeObserver !== "undefined" && shelfRef.current
        ? new ResizeObserver(updateSize)
        : null;
    if (observer && shelfRef.current) observer.observe(shelfRef.current);
    window.addEventListener("resize", updateSize);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", updateSize);
    };
  }, [getCardCenter, snappedIndex]);

  useEffect(() => () => cancelSnapTween(), [cancelSnapTween]);

  const activeIndex = (() => {
    if (snappedIndex !== null && snappedIndex < displayProducts.length) {
      return snappedIndex;
    }
    const container = shelfRef.current;
    if (!container) return 0;
    const cRect = container.getBoundingClientRect();
    let bestIdx = 0;
    let bestDist = Infinity;
    cardRefs.current.forEach((card, idx) => {
      if (!card) return;
      const r = card.getBoundingClientRect();
      const cx = r.left - cRect.left + r.width / 2;
      const cy = r.top - cRect.top + r.height / 2;
      const d = Math.hypot(cx - lensPos.x, cy - lensPos.y);
      if (d < bestDist) {
        bestDist = d;
        bestIdx = idx;
      }
    });
    return bestIdx;
  })();

  const activeProduct = displayProducts[activeIndex] ?? displayProducts[0];

  function handleFreeMove(nx: number, ny: number) {
    cancelSnapTween();
    setSnappedIndex(null);
    setLensPos({ x: nx, y: ny });
  }

  function handleStepKey(dx: number, dy: number) {
    cancelSnapTween();
    setSnappedIndex(null);
    const el = shelfRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const pad = Math.min(lensDiameter * 0.25, 48);
    setLensPos((prev) => ({
      x: Math.min(Math.max(prev.x + dx, pad), Math.max(pad, rect.width - pad)),
      y: Math.min(Math.max(prev.y + dy, pad), Math.max(pad, rect.height - pad)),
    }));
  }

  const radius = lensDiameter / 2;
  const clipStyle = inspectAll
    ? "none"
    : `circle(${radius}px at ${lensPos.x}px ${lensPos.y}px)`;

  return (
    <section
      id="shelf"
      aria-labelledby="shelf-heading"
      className="mt-12 border-t border-[var(--hairline)] pt-12 sm:mt-16 sm:pt-16"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
              {translate("contents.home.shelf")}
            </span>
            <span className="rounded-full border border-[var(--hairline)] bg-[var(--surface-2)] px-2.5 py-0.5 text-xs text-[var(--muted)]">
              {translate("shelf.sampleBadge")}
            </span>
          </div>
          <h2
            id="shelf-heading"
            className="font-serif mt-2 text-2xl font-medium leading-[30px] tracking-[-0.015em] text-[var(--ink)] sm:text-[30px] sm:leading-[36px]"
          >
            {translate("shelf.heading")}
          </h2>
          <p className="mt-2 max-w-[60ch] text-sm leading-6 text-[var(--muted)] sm:text-base">
            {translate("shelf.lead")}
          </p>
        </div>

        <button
          type="button"
          onClick={() => setInspectAll((prev) => !prev)}
          aria-pressed={inspectAll}
          className={`btn-flat shrink-0 ${
            inspectAll ? "border-[var(--aqua-deep)] bg-[var(--surface-2)] text-[var(--aqua-deep)]" : ""
          }`}
        >
          <Icon name="eye" size={16} />
          <span>{translate(inspectAll ? "shelf.toggleUseLoupe" : "shelf.toggleInspectAll")}</span>
        </button>
      </div>

      <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label={translate("shelf.jumpGroupAria")}>
        {displayProducts.map((item, idx) => {
          const selected = activeProduct?.id === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                if (inspectAll) setInspectAll(false);
                snapToCard(idx);
              }}
              aria-pressed={selected && !inspectAll}
              className={`btn-flat text-xs ${
                selected && !inspectAll
                  ? "border-[var(--aqua-deep)] bg-[var(--surface-2)] font-semibold text-[var(--aqua-deep)]"
                  : ""
              }`}
            >
              <span className="num text-[var(--muted)]">{idx + 1}.</span>
              <span>{item.brand.split(" ")[0]}</span>
            </button>
          );
        })}
      </div>

      <div ref={shelfRef} className="relative mt-5 select-none">
        <div aria-hidden={inspectAll} className="grid grid-cols-2 gap-2 sm:gap-4 lg:grid-cols-3">
          {displayProducts.map((product, idx) => (
            <div
              key={product.id}
              ref={(el) => {
                cardRefs.current[idx] = el;
              }}
              onClick={() => {
                if (!inspectAll) snapToCard(idx);
              }}
              className={`panel flex min-w-0 flex-col justify-between overflow-hidden p-2.5 sm:p-4 transition-colors ${
                !inspectAll ? "cursor-pointer hover:border-[var(--aqua-deep)]" : ""
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-1 text-xs text-[var(--muted)]">
                <span className="min-w-0 truncate font-medium">{product.brand}</span>
                <span className="shrink-0 rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-[11px]">
                  {product.retailer}
                </span>
              </div>

              <h3 className="mt-2 min-h-[44px] break-words text-sm font-medium leading-[22px] text-[var(--ink)]">
                {product.name}
              </h3>

              <div className="my-2 flex h-[96px] sm:h-[135px] items-center justify-center">
                <PackageSpecimenSvg
                  productId={product.id}
                  brand={product.brand}
                  sizeLabel={product.new_size}
                  weightDeltaPct={product.weight_delta_pct}
                  revealed={false}
                />
              </div>

              <div className="flex min-h-[54px] flex-wrap items-center justify-between gap-x-2 gap-y-1 border-t border-[var(--hairline)] pt-3">
                <div className="min-w-0">
                  <span className="block text-[11px] uppercase tracking-wider text-[var(--muted)]">
                    {translate("shelf.shelfTag")}
                  </span>
                  <span className="num text-base font-semibold text-[var(--ink)] sm:text-lg">
                    {formatUsd(product.shelf_price)}
                  </span>
                </div>
                <span className="text-xs text-[var(--muted)]">
                  {locale === "vi" ? (activeIndex === idx || inspectAll ? "Đã thay đổi" : "Soi kích cỡ") : (activeIndex === idx || inspectAll ? "Size changed" : "Inspect size")}
                </span>
              </div>
            </div>
          ))}
        </div>

        <div
          aria-hidden={!inspectAll}
          style={{
            clipPath: clipStyle,
            WebkitClipPath: clipStyle,
          }}
          className={`absolute inset-0 z-10 grid grid-cols-2 gap-2 sm:gap-4 lg:grid-cols-3 ${
            inspectAll ? "pointer-events-auto" : "pointer-events-none"
          }`}
        >
          {displayProducts.map((product) => (
            <div
              key={`${product.id}-xray`}
              className="flex min-w-0 flex-col justify-between overflow-hidden rounded-[4px] border border-[var(--aqua-deep)] bg-[var(--surface-2)] p-2.5 sm:p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-1 text-xs">
                <span className="min-w-0 truncate font-semibold text-[var(--aqua-deep)]">
                  {product.brand}
                </span>
                <span className="num shrink-0 rounded-[2px] border border-[var(--alert)] bg-[var(--surface)] px-2 py-0.5 text-[11px] font-semibold text-[var(--alert)]">
                  {translate("shelf.sizeLossBadge", { pct: product.weight_delta_pct.toFixed(1) })}
                </span>
              </div>

              <h3 className="mt-2 min-h-[44px] break-words text-sm font-medium leading-[22px] text-[var(--ink)]">
                {product.name}
              </h3>

              <div className="my-2 flex h-[96px] sm:h-[135px] items-center justify-center">
                <div className="w-full scale-[1.04]">
                  <PackageSpecimenSvg
                    productId={product.id}
                    brand={product.brand}
                    sizeLabel={translate("shelf.sizeTransition", { oldSize: product.old_size, newSize: product.new_size })}
                    weightDeltaPct={product.weight_delta_pct}
                    revealed={true}
                  />
                </div>
              </div>

              <div className="flex min-h-[54px] flex-wrap items-center justify-between gap-x-2 gap-y-1 border-t border-[var(--hairline-strong)] pt-3">
                <div className="min-w-0">
                  <span className="block text-[11px] uppercase tracking-wider text-[var(--aqua-deep)]">
                    {translate("shelf.trueUnitCost")}
                  </span>
                  <div className="flex items-baseline gap-2">
                    <span className="num break-words text-sm font-semibold text-[var(--ink)] sm:text-base">
                      {formatUnitPrice(product.unit_price_display, product.unit_label, locale)}
                    </span>
                  </div>
                </div>
                <div className="min-w-0 sm:text-right">
                  <span className="num block text-sm font-semibold text-[var(--alert)]">
                    +{product.unit_price_inflation_pct.toFixed(2)}%
                  </span>
                  {inspectAll ? (
                    <Link
                      href={`/products/${product.id}`}
                      className="text-xs font-medium text-[var(--aqua-deep)] underline underline-offset-4"
                    >
                      {translate("shelf.caseFileLink")}
                    </Link>
                  ) : (
                    <span className="num block break-words text-[11px] text-[var(--muted)]">
                      {translate("shelf.sizeTransition", { oldSize: product.old_size, newSize: product.new_size })}
                    </span>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>

        <JewellersLoupe
          x={lensPos.x}
          y={lensPos.y}
          diameter={lensDiameter}
          containerRef={shelfRef}
          activeLabel={activeProduct?.name ?? "Specimen"}
          interactive={!inspectAll}
          isDragging={isDragging}
          hidden={inspectAll}
          onMove={handleFreeMove}
          onDragStateChange={(dragging) => {
            if (dragging) cancelSnapTween();
            setIsDragging(dragging);
          }}
          onStepKey={handleStepKey}
          onSelectIndex={(idx) => snapToCard(idx)}
          onActivateSelected={() => {
            if (activeProduct) {
              router.push(localize(`/products/${activeProduct.id}`));
            }
          }}
        />
      </div>

      {activeProduct ? (
        <div className="panel-tint mt-5 flex flex-col justify-between gap-4 p-4 sm:flex-row sm:items-center">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--aqua-deep)]">
              <span className="font-semibold uppercase tracking-wider">{translate("contents.home.underLens")}</span>
              <span className="num rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-2 py-0.5 text-[var(--ink)]">
                {translate("shelf.sizeTransition", { oldSize: activeProduct.old_size, newSize: activeProduct.new_size })}
              </span>
              <span className="num font-semibold text-[var(--alert)]">
                {translate("shelf.volumeDelta", { pct: activeProduct.weight_delta_pct.toFixed(1) })}
              </span>
            </div>
            <p className="mt-1.5 text-sm font-medium text-[var(--ink)]">
              {activeProduct.name} ({activeProduct.brand})
            </p>
            <p className="mt-0.5 text-xs text-[var(--muted)]">
              {translate("shelf.activeSummary", {
                shelfPrice: formatUsd(activeProduct.shelf_price),
                unitPrice: formatUnitPrice(activeProduct.unit_price_display, activeProduct.unit_label, locale),
                inflation: formatPercent(activeProduct.unit_price_inflation_pct, { decimals: 2, signed: true }),
              })}
            </p>
          </div>

          <Link href={`/products/${activeProduct.id}`} className="btn-flat shrink-0">
            <span>{translate("shelf.openCaseFile")}</span>
            <Icon name="arrowRight" size={16} />
          </Link>
        </div>
      ) : null}

      <div className="mt-8 flex flex-wrap items-center justify-between gap-4 border-t border-[var(--hairline)] pt-6">
        <p className="text-sm text-[var(--muted)]">
          {translate("shelf.nextPrompt")}
        </p>
        <Link href="/wall" className="btn-flat btn-accent">
          <span>{translate("shelf.nextCta")}</span>
          <Icon name="arrowRight" size={16} />
        </Link>
      </div>
    </section>
  );
}
