"use client";

import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { Icon } from "@/components/Icon";
import { useI18n } from "@/i18n/context";
import { useReducedMotion } from "@/hooks/useReducedMotion";

export function BackToTop() {
  const { t } = useI18n();
  const reduced = useReducedMotion();
  const pathname = usePathname();
  const [visible, setVisible] = useState(false);
  const returning = useRef(false);

  useEffect(() => {
    returning.current = false;
    const update = () => {
      setVisible(window.scrollY > 560);
      if (returning.current && window.scrollY < 2) {
        returning.current = false;
        document.getElementById("main-content")?.focus({ preventScroll: true });
      }
    };
    let notices = new Set<Element>();
    const visibleNotices = new Set<Element>();
    const root = document.documentElement;
    const observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          visibleNotices.add(entry.target);
        } else {
          visibleNotices.delete(entry.target);
        }
      }
      root.dataset.noticeVisible = String(visibleNotices.size > 0);
    });
    const syncNotices = () => {
      const next = new Set(document.querySelectorAll("[data-floating-notice]"));
      for (const notice of notices) {
        if (!next.has(notice)) {
          observer.unobserve(notice);
          visibleNotices.delete(notice);
        }
      }
      for (const notice of next) if (!notices.has(notice)) observer.observe(notice);
      notices = next;
      root.dataset.noticeVisible = String(visibleNotices.size > 0);
    };
    const mutations = new MutationObserver(syncNotices);
    mutations.observe(document.body, { childList: true, subtree: true });
    syncNotices();
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => {
      observer.disconnect();
      mutations.disconnect();
      delete root.dataset.noticeVisible;
      window.removeEventListener("scroll", update);
    };
  }, [pathname]);

  if (!visible) return null;
  return <button type="button" className="back-to-top" aria-label={t("navigation.backToTop")}
    title={t("navigation.backToTop")} onClick={() => {
      returning.current = true;
      window.scrollTo({ top: 0, behavior: reduced ? "instant" : "smooth" });
    }}>
    <Icon name="arrowUp" size={20} />
  </button>;
}
