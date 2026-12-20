"use client";

import { type ReactNode, useEffect, useRef } from "react";

export function MobileDisclosure({ label, children, initiallyOpen = false, anchorIds = [] }: {
  label: string; children: ReactNode; initiallyOpen?: boolean; anchorIds?: readonly string[];
}) {
  const ref = useRef<HTMLDetailsElement>(null);
  const anchorKey = anchorIds.join("|");
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const desktop = window.matchMedia("(min-width: 1024px)");
    const extraIds = anchorKey ? anchorKey.split("|") : [];
    const matchesHash = (rawHash: string) => {
      if (!rawHash || rawHash === "#") return null;
      let id = "";
      try { id = decodeURIComponent(rawHash.slice(1)); } catch { return null; }
      const target = document.getElementById(id);
      if (!target) return null;
      if (element.contains(target) || extraIds.includes(id)) return target;
      return null;
    };
    const reveal = () => {
      const target = matchesHash(window.location.hash);
      if (target) {
        element.open = true;
        requestAnimationFrame(() => target.scrollIntoView({ block: "start" }));
      }
    };
    const resize = () => { element.open = desktop.matches || initiallyOpen; reveal(); };
    const click = (event: MouseEvent) => {
      const anchor = (event.target as Element).closest("a[href*='#']") as HTMLAnchorElement | null;
      if (!anchor) return;
      try {
        const parsed = new URL(anchor.href, window.location.href);
        if (parsed.pathname !== window.location.pathname) return;
        if (matchesHash(parsed.hash)) element.open = true;
      } catch { /* Ignore malformed anchor URLs. */ }
    };
    resize();
    desktop.addEventListener("change", resize);
    window.addEventListener("hashchange", reveal);
    window.addEventListener("popstate", reveal);
    window.addEventListener("sd-section", reveal);
    document.addEventListener("click", click, true);
    return () => {
      desktop.removeEventListener("change", resize);
      window.removeEventListener("hashchange", reveal);
      window.removeEventListener("popstate", reveal);
      window.removeEventListener("sd-section", reveal);
      document.removeEventListener("click", click, true);
    };
  }, [initiallyOpen, anchorKey]);
  return <details ref={ref} className="mobile-disclosure" open={initiallyOpen}>
    <summary>{label}</summary>
    <div className="disclosure-body">{children}</div>
  </details>;
}
