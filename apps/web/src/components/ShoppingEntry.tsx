"use client";

import Link from "next/link";
import { useI18n } from "@/i18n/context";

export function ShoppingEntry() {
  const { t, href } = useI18n();
  return <aside className="flex flex-col gap-3 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface-2)] p-4 sm:flex-row sm:items-center sm:justify-between">
    <p className="max-w-[65ch] text-sm leading-6">{t("shop.homeIntro")}</p>
    <Link className="btn-flat btn-accent shrink-0 self-start" href={href("/shop")}>{t("shop.open")}</Link>
  </aside>;
}
