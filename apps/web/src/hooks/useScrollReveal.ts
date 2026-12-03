"use client";

import { useEffect, type RefObject } from "react";

const REDUCED_QUERY = "(prefers-reduced-motion: reduce)";
const REVEAL_MS = 650;

/**
 * Reveals `[data-reveal]` blocks inside `root` as they intersect the viewport.
 * Leaves everything statically visible when reduced motion is preferred.
 */
export function useScrollReveal(root: RefObject<HTMLElement | null>, selector = "[data-reveal]") {
  useEffect(() => {
    const element = root.current;
    if (!element || typeof IntersectionObserver === "undefined") return;

    const media = window.matchMedia(REDUCED_QUERY);
    let stop = () => {};

    function arm(): () => void {
      if (!element) return () => {};
      const seen = new WeakSet<Element>();
      const pending = new Set<HTMLElement>();
      const timers = new Set<number>();
      let stopped = false;

      const observer = new IntersectionObserver(
        (entries) => {
          if (stopped) return;
          let index = 0;
          for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            const block = entry.target as HTMLElement;
            observer.unobserve(block);
            const delay = Math.min(Math.max(index++, 0), 4) * 60;
            block.style.setProperty("--reveal-delay", `${delay}ms`);
            block.dataset.reveal = "in";
            const timer = window.setTimeout(() => {
              timers.delete(timer);
              delete block.dataset.reveal;
              block.style.removeProperty("--reveal-delay");
              pending.delete(block);
            }, REVEAL_MS);
            timers.add(timer);
          }
        },
        { rootMargin: "0px 0px -6% 0px" },
      );

      const scan = () => {
        if (stopped) return;
        for (const block of element.querySelectorAll<HTMLElement>(selector)) {
          if (seen.has(block)) continue;
          seen.add(block);
          pending.add(block);
          block.dataset.reveal = "pending";
          observer.observe(block);
        }
      };

      const mutations = new MutationObserver(scan);
      mutations.observe(element, { childList: true, subtree: true });
      scan();

      return () => {
        stopped = true;
        mutations.disconnect();
        observer.disconnect();
        for (const timer of timers) window.clearTimeout(timer);
        for (const block of pending) {
          delete block.dataset.reveal;
          block.style.removeProperty("--reveal-delay");
        }
        pending.clear();
      };
    }

    function update() {
      stop();
      stop = media.matches ? () => {} : arm();
    }

    update();
    media.addEventListener("change", update);
    return () => {
      media.removeEventListener("change", update);
      stop();
    };
  }, [root, selector]);
}
