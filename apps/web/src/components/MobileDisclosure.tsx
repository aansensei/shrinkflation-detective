"use client";

import { type ReactNode, useEffect, useRef } from "react";

export function MobileDisclosure({ label, children, initiallyOpen = false }: {
  label: string; children: ReactNode; initiallyOpen?: boolean;
}) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const desktop = window.matchMedia("(min-width: 1024px)");
    const reveal = () => {
      const target = document.getElementById(decodeURIComponent(window.location.hash.slice(1)));
      if (target && element.contains(target)) {
        element.open = true;
        requestAnimationFrame(() => target.scrollIntoView({ block: "start" }));
      }
    };
    const resize = () => { element.open = desktop.matches || initiallyOpen; reveal(); };
    const click = (event: MouseEvent) => {
      const anchor = (event.target as Element).closest('a[href^="#"]');
      const hash = anchor?.getAttribute("href");
      const target = hash ? document.getElementById(decodeURIComponent(hash.slice(1))) : null;
      if (target && element.contains(target)) element.open = true;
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
  }, [initiallyOpen]);
  return <details ref={ref} className="mobile-disclosure" open={initiallyOpen}>
    <summary>{label}</summary>
    <div className="disclosure-body">{children}</div>
  </details>;
}
