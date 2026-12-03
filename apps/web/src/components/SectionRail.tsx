"use client";

import { type MouseEvent, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { BottomSheet } from "@/components/BottomSheet";
import { Icon } from "@/components/Icon";
import { activeSection } from "@/lib/sectionPosition";

type Section = { id: string; label: string };

const sectionsByPage: Record<string, Section[]> = {
  "/": [{ id: "story", label: "Story" }, { id: "shelf", label: "Lens shelf" }],
  "/wall": [{ id: "wall", label: "Evidence ledger" }, { id: "top-case", label: "Top case" }],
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
    { id: "author", label: "Author" },
    { id: "disclaimer", label: "Disclaimer" },
  ],
  "/macro-health": [
    { id: "macro-overview", label: "Overview" },
    { id: "macro-chart", label: "Price trends" },
    { id: "measured-health", label: "Measured health" },
  ],
};

export function SectionRail() {
  const pathname = usePathname();
  const route = pathname.startsWith("/products/") ? "/products" : pathname.replace(/\/$/, "") || "/";
  const [present, setPresent] = useState<Section[]>(sectionsByPage[route] ?? []);
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    setOpen(false);
    const candidates = sectionsByPage[route] ?? [];
    const roots = candidates.flatMap((section) => {
      const target = document.getElementById(section.id);
      return target ? [{ section, target }] : [];
    });
    setPresent(roots.map(({ section }) => section));
    let frame = 0;
    function update() {
      frame = 0;
      const root = document.scrollingElement;
      const bottom = root ? root.scrollHeight - window.scrollY - window.innerHeight <= 3 : false;
      const positions = roots.map(({ target }) => target.getBoundingClientRect().top);
      setActive(activeSection(positions, window.innerHeight, bottom));
      if (window.innerWidth >= 1180) setOpen(false);
    }
    function schedule() {
      if (!frame) frame = requestAnimationFrame(update);
    }
    schedule();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      cancelAnimationFrame(frame);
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
  const items = present.map(({ id, label }, index) => (
    <li key={id} data-read={index <= active}>
      <a className="rail-link" aria-label={label} href={`#${id}`} onClick={(event) => jump(event, id)}
        aria-current={index === active ? "location" : undefined}>
        <span className="rail-tick" aria-hidden="true" />
        <span className="rail-label">{label}</span>
      </a>
    </li>
  ));

  return <>
    <nav className="section-rail" aria-label="On this page"><ol>{items}</ol></nav>
    <button type="button" className="contents-pill btn-flat" onClick={() => setOpen(true)}
      aria-haspopup="dialog" aria-expanded={open} aria-label={`Contents, section ${active + 1} of ${present.length}`}>
      <Icon name="ruler" size={16} />
      <span className="num">{active + 1} / {present.length}</span>
    </button>
    <BottomSheet open={open} onClose={() => setOpen(false)} label="Contents">
      <div className="sheet-heading">
        <h2>Contents</h2>
        <button data-initial-focus type="button" className="btn-flat" onClick={() => setOpen(false)} aria-label="Close contents">
          <Icon name="close" size={16} />
        </button>
      </div>
      <ol className="contents-items">{items}</ol>
    </BottomSheet>
  </>;
}
