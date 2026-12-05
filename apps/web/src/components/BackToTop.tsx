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
      setVisible(window.scrollY > 320);
      if (returning.current && window.scrollY < 2) {
        returning.current = false;
        document.getElementById("main-content")?.focus({ preventScroll: true });
      }
    };
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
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
