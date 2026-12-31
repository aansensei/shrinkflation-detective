"use client";

import { type MouseEvent, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { BottomSheet } from "@/components/BottomSheet";
import { Icon } from "@/components/Icon";
import { LanguageSwitch, useI18n } from "@/i18n/context";
import { stripLocalePrefix } from "@/i18n/routes";
import { activeSection } from "@/lib/sectionPosition";

type Section = { id: string; label: string };

const sectionsByPage: Record<string, Section[]> = {
  "/shop": [
    { id: "shop-compare", label: "Compare" },
  ],
  "/shop/tools": [
    { id: "price-book", label: "Price book" },
    { id: "basket-analysis", label: "Constant-quantity basket" },
    { id: "checkout-planner", label: "Checkout planner" },
    { id: "real-prices", label: "Real prices" },
    { id: "shop-source", label: "Data source" },
  ],
  "/": [
    { id: "story", label: "Story" },
    { id: "study-headline", label: "Main finding" },
    { id: "project-overview", label: "The project" },
    { id: "shelf", label: "Lens shelf" },
    { id: "overview-explore", label: "Explore" },
  ],
  "/findings": [
    { id: "headline-sizes", label: "Yearly pattern" },
    { id: "size-categories", label: "Categories" },
    { id: "case-browser", label: "Case browser" },
    { id: "shop-cta", label: "Compare packages" },
    { id: "price-history", label: "Price history" },
  ],
  "/method": [
    { id: "method-overview", label: "Sample and parser" },
    { id: "method-sensitivities", label: "Sensitivities" },
    { id: "method-limits", label: "Limits and BLS" },
    { id: "barcode-experiment", label: "Cross-barcode experiment" },
    { id: "method-built-not-run", label: "Built, not run" },
  ],
  "/wall": [
    { id: "real-summary", label: "Collection" },
    { id: "real-ledger", label: "Price changes" },
    { id: "price-evidence", label: "Evidence" },
    { id: "real-source", label: "Source" },
  ],
  "/history": [
    { id: "real-summary", label: "Collection" },
    { id: "real-ledger", label: "Price changes" },
    { id: "price-evidence", label: "Evidence" },
    { id: "real-source", label: "Source" },
  ],
  "/examples": [{ id: "story", label: "Story" }, { id: "shelf", label: "Lens shelf" }],
  "/products": [
    { id: "case-overview", label: "Case overview" },
    { id: "package-timeline", label: "Package timeline" },
    { id: "forecast", label: "Forecast" },
    { id: "attribution", label: "Price drivers" },
    { id: "basket-assay", label: "Buying impact" },
  ],
  "/play": [{ id: "quiz", label: "Spot the Shrink" }, { id: "receipt", label: "Annual receipt" }],
  "/about": [
    { id: "real-vs-sample", label: "Real and sample data" },
    { id: "method", label: "Method" },
    { id: "sources", label: "Sources" },
    { id: "roadmap", label: "Build notes" },
    { id: "built-with", label: "Built with" },
    { id: "author", label: "Author" },
    { id: "disclaimer", label: "Disclaimer" },
  ],
  "/lab": [
    { id: "real-summary", label: "Collection" },
    { id: "real-readiness", label: "Model readiness" },
    { id: "matching-queue-lab", label: "Matching queue lab" },
    { id: "matching-review-workbench", label: "Matching review" },
    { id: "secondary-lab", label: "Sample lab" },
    { id: "real-source", label: "Source" },
  ],
  "/macro-health": [
    { id: "real-summary", label: "Collection" },
    { id: "real-readiness", label: "Model readiness" },
    { id: "matching-queue-lab", label: "Matching queue lab" },
    { id: "matching-review-workbench", label: "Matching review" },
    { id: "blind-review-study", label: "Blind study" },
    { id: "secondary-lab", label: "Sample lab" },
    { id: "real-source", label: "Source" },
  ],
};

export function SectionRail() {
  const pathname = usePathname();
  const { t, locale } = useI18n();
  const normalized = stripLocalePrefix(pathname);
  const route = normalized.startsWith("/products/") ? "/products" : normalized;
  const [present, setPresent] = useState<Section[]>(sectionsByPage[route] ?? []);
  const [active, setActive] = useState(0);
  const [ready, setReady] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    setOpen(false);
    const candidates = sectionsByPage[route] ?? [];
    let roots = candidates.flatMap((section) => {
      const target = document.getElementById(section.id);
      return target ? [{ section, target }] : [];
    });
    setPresent(roots.map(({ section }) => section));
    let frame = 0;
    function update() {
      frame = 0;
      const root = document.scrollingElement;
      const bottom = root ? root.scrollHeight - window.scrollY - window.innerHeight <= 3 : false;
      const positions = roots.map(({ target }) => {
        const details = target.closest("details.mobile-disclosure") as HTMLDetailsElement | null;
        if (details && !details.open) return details.getBoundingClientRect().top;
        return target.getBoundingClientRect().top;
      });
      setActive(activeSection(positions, window.innerHeight, bottom));
      if (window.innerWidth >= 1180) setOpen(false);
    }
    function schedule() {
      if (!frame) frame = requestAnimationFrame(update);
    }
    const observer = new MutationObserver(() => {
      const next = candidates.flatMap((section) => {
        const target = document.getElementById(section.id);
        return target ? [{ section, target }] : [];
      });
      if (next.map(({ section }) => section.id).join() !== roots.map(({ section }) => section.id).join()) {
        setPresent(next.map(({ section }) => section));
      }
      roots = next;
      schedule();
    });
    const main = document.querySelector("main");
    if (main) observer.observe(main, { childList: true, subtree: true });
    schedule();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    setReady(true);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
    };
  }, [pathname, route]);

  function jump(event: MouseEvent<HTMLAnchorElement>, id: string) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    setOpen(false);
    requestAnimationFrame(() => {
      if (window.location.hash !== `#${id}`) window.history.pushState(null, "", `#${id}`);
      window.dispatchEvent(new Event("sd-section"));
      document.getElementById(id)?.scrollIntoView({
        block: "start",
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
      });
    });
  }

  if (present.length < 2) return null;
  const translations: Record<string, string> = {
    "real-summary": t("real.summary"), "real-ledger": t("real.ledger"),
    "price-evidence": t("real.evidence"), "real-readiness": t("real.readiness"),
    "real-source": t("shop.sourceTitle"),
    "journey-next": t("journey.heading"),
    "matching-queue-lab": t("matchingLab.title"),
    "secondary-lab": t("journey.secondaryLabTitle"),
    "shop-compare": t("shop.compareTitle"),
    "shop-tools-link": t("shop.toolsLinkTitle"),
    "price-book": t("priceBook.title"),
    "basket-analysis": t("basket.title"),
    "checkout-planner": t("checkout.title"),
    "real-prices": t("shop.catalogTitle"),
    "shop-source": t("shop.sourceTitle"),
    "study-headline": t("overview.study.eyebrow"),
    "headline-sizes": t("study.headline.title"),
    "project-overview": t("overview.sectionProject"),
    "overview-explore": t("overview.explore.title"),
    "size-categories": t("study.categories.title"),
    "case-browser": t("study.cases.title"),
    "shop-cta": t("study.shopCta.button"),
    "price-history": t("priceStudy.eyebrow"),
    "method-overview": t("methodStudy.railOverview"),
    "method-sensitivities": t("methodStudy.railSensitivities"),
    "method-limits": t("methodStudy.railLimits"),
    "barcode-experiment": t("methodStudy.railBarcodeExperiment"),
    "method-built-not-run": t("methodStudy.railBuiltNotRun"),
    story: t("contents.home.story"), shelf: t("contents.home.shelf"),
    wall: t("contents.wall.filters"), "top-case": t("contents.wall.next"),
    "case-overview": locale === "vi" ? "Tổng quan" : "Case overview",
    "package-timeline": t("contents.case.tape"), forecast: t("contents.case.forecast"),
    attribution: t("contents.case.scale"), "basket-assay": t("contents.case.assay"),
    quiz: t("contents.play.spot"), receipt: t("contents.play.receipt"),
    "real-vs-sample": t("contents.about.realVsSample"), method: t("contents.about.method"),
    sources: t("contents.about.sources"), roadmap: t("contents.about.roadmap"),
    "built-with": locale === "vi" ? "Công nghệ sử dụng" : "Built with",
    author: t("contents.about.author"), disclaimer: t("contents.about.disclaimer"),
    "macro-overview": locale === "vi" ? "Tổng quan" : "Overview",
    "macro-chart": t("contents.macro.chart"),
    "measured-health": locale === "vi" ? "Đánh giá mô hình" : "Measured health",
  };
  const items = present.map(({ id, label: english }, index) => {
    const label = translations[id] ?? english;
    return (
    <li key={id} data-read={index <= active}>
      <a className="rail-link" aria-label={label} href={`#${id}`} onClick={(event) => jump(event, id)}
        aria-current={index === active ? "location" : undefined}>
        <span className="rail-tick" aria-hidden="true" />
        <span className="rail-label">{label}</span>
      </a>
    </li>
    );
  });

  return <>
    <nav className="section-rail" aria-label={t("contents.railLabel")}><ol>{items}</ol></nav>
    {ready && <button type="button" className="contents-pill btn-flat" data-ready={ready} onClick={() => setOpen(true)}
      aria-haspopup="dialog" aria-expanded={open} aria-label={`${t("contents.sheetButton")}, ${t("contents.progressLabel", { current: active + 1, total: present.length })}`}>
      <Icon name="ruler" size={16} />
      <span className="num">{active + 1} / {present.length}</span>
    </button>}
    <BottomSheet open={open} onClose={() => setOpen(false)} label={t("contents.sheetButton")}>
      <div className="sheet-heading">
        <h2>{t("contents.sheetButton")}</h2>
        <button data-initial-focus type="button" className="btn-flat" onClick={() => setOpen(false)} aria-label={t("contents.sheetClose")}>
          <Icon name="close" size={16} />
        </button>
      </div>
      <ol className="contents-items">{items}</ol>
      <div className="px-4 pb-4"><LanguageSwitch compact onSwitch={() => setOpen(false)} /></div>
    </BottomSheet>
  </>;
}
