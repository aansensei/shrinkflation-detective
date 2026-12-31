"use client";

import { useI18n } from "@/i18n/context";
import { PackageSizeStudySections } from "@/components/PackageSizeStudySections";
import { PriceHistoryStudy } from "@/components/PriceHistoryStudy";

export function StudyFindingsPage() {
  const { t } = useI18n();
  return <div className="space-y-8">
    <header className="space-y-3 border-b border-[var(--hairline)] pb-6">
      <p className="text-xs font-semibold uppercase tracking-widest text-[var(--aqua-deep)]">{t("nav.finding")}</p>
      <h1 className="max-w-[24ch] font-serif text-3xl font-semibold leading-tight sm:text-5xl">{t("study.meta.homeTitle")}</h1>
      <p className="max-w-[70ch] text-sm leading-6 text-[var(--muted)]">{t("study.meta.homeDescription")}</p>
    </header>
    <PackageSizeStudySections />
    <PriceHistoryStudy />
  </div>;
}
