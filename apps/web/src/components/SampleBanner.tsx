"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BottomSheet } from "@/components/BottomSheet";
import { useI18n } from "@/i18n/context";
import { stripLocalePrefix } from "@/i18n/routes";
import { Icon } from "@/components/Icon";

export function SampleBanner({ visible }: { visible: boolean }) {
  const pathname = stripLocalePrefix(usePathname());
  const { t, href } = useI18n();
  const [open, setOpen] = useState(false);
  if (!visible || ["/", "/method", "/wall", "/history", "/shop", "/shop/tools", "/lab", "/macro-health", "/about"].includes(pathname)) return null;

  return <div className="border-b border-[var(--hairline)] bg-[var(--surface-2)]">
    <div className="mx-auto flex w-full max-w-7xl items-center justify-between gap-2 px-4 py-1.5">
      <button className="sample-badge btn-flat" type="button" aria-haspopup="dialog" aria-expanded={open}
        onClick={() => setOpen(true)}>
        <Icon name="info" size={16} />
        <span>{t("sampleBanner.collapsedLabel")}</span>
      </button>
    </div>
    <BottomSheet open={open} onClose={() => setOpen(false)} label={t("sampleBanner.collapsedLabel")}>
      <div className="sheet-heading">
        <h2>{t("sampleBanner.collapsedLabel")}</h2>
        <button data-initial-focus type="button" className="btn-flat" onClick={() => setOpen(false)}
          aria-label="Close sample notice"><Icon name="close" size={16} /></button>
      </div>
      <p className="px-4 pb-2 text-sm">{t("sampleBanner.body")}</p>
      <Link href={href("/about#disclaimer")} onClick={() => setOpen(false)} className="btn-flat mx-4 mb-4">{t("sampleBanner.link")}</Link>
    </BottomSheet>
  </div>;
}
