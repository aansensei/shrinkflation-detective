"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Command } from "cmdk";
import { BottomSheet } from "@/components/BottomSheet";
import { useI18n } from "@/i18n/context";
import { Icon } from "@/components/Icon";
import { FICTIONAL_PRODUCTS } from "@/mocks/sampleData";

export const OPEN_PALETTE_EVENT = "sd-open-palette";

interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const ROUTE_ITEMS = [
  { label: "Real prices and package comparison", href: "/shop", pathLabel: "/shop" },
  { label: "Story: Ho Chi Minh City Noodle Bowl", href: "/", pathLabel: "/" },
  { label: "Shelf: Jeweller's Loupe Specimen Shelf", href: "/#shelf", pathLabel: "/#shelf" },
  { label: "Wall of Shame: Sortable Shrinkflation Ledger", href: "/wall", pathLabel: "/wall" },
  { label: "Spot the Shrink and Annual Receipt", href: "/play", pathLabel: "/play" },
  { label: "Macro & MLOps Health", href: "/macro-health", pathLabel: "/macro-health" },
  { label: "Collected Price History", href: "/history", pathLabel: "/history" },
  { label: "About and method", href: "/about", pathLabel: "/about" },
  { label: "Author", href: "/about#author", pathLabel: "/about#author" },
] as const;

export function CommandPalette({ open, onOpenChange }: CommandPaletteProps) {
  const router = useRouter();
  const { t, href: localizedHref, locale } = useI18n();

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        onOpenChange(!open);
      } else if (event.key === "Escape" && open) {
        onOpenChange(false);
      }
    }
    function onOpenEvent() {
      onOpenChange(true);
    }
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener(OPEN_PALETTE_EVENT, onOpenEvent);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener(OPEN_PALETTE_EVENT, onOpenEvent);
    };
  }, [open, onOpenChange]);

  if (!open) return null;

  function navigate(href: string) {
    onOpenChange(false);
    router.push(localizedHref(href));
  }

  return (
    <BottomSheet open={open} onClose={() => onOpenChange(false)} label={t("palette.dialogAria")}>
        <Command label={t("palette.dialogAria")}>
          <div className="flex items-center gap-2 border-b border-[var(--hairline)] px-3 py-2">
            <Icon name="search" size={16} className="shrink-0 text-[var(--aqua-deep)]" />
            <Command.Input
              data-initial-focus
              placeholder={t("palette.placeholder")}
              className="min-h-[40px] min-w-0 w-full bg-transparent text-base text-[var(--ink)] placeholder:text-[var(--muted)] focus:outline-none"
            />
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              aria-label={t("palette.closeAria")}
              className="btn-flat min-h-[44px] min-w-[44px] px-2"
            >
              <Icon name="close" size={16} />
            </button>
          </div>
          <Command.List className="max-h-80 overflow-y-auto p-2 text-sm">
            <Command.Empty className="px-3 py-6 text-center text-xs text-[var(--muted)]">
              {t("palette.empty")}
            </Command.Empty>
            <Command.Group
              heading={t("palette.groupScreens")}
              className="px-2 py-1 text-[11px] font-medium text-[var(--muted)]"
            >
              {ROUTE_ITEMS.map((item) => (
                <Command.Item
                  key={item.href}
                  value={`${item.label} ${item.pathLabel} ${item.href === "/shop" ? t("nav.realPrices") : ""}`}
                  onSelect={() => navigate(item.href)}
                  className="flex min-h-[44px] cursor-pointer items-center justify-between gap-2 rounded-[2px] px-2.5 py-2 text-sm text-[var(--ink)] aria-selected:bg-[var(--surface-2)] aria-selected:text-[var(--aqua-deep)]"
                >
                  <span>{locale === "vi" ? ({ "/shop": t("nav.realPrices"), "/": t("palette.route.story"), "/#shelf": t("palette.route.shelf"), "/wall": t("palette.route.wall"), "/play": t("palette.route.play"), "/macro-health": t("palette.route.macro"), "/history": t("palette.route.history"), "/about": t("palette.route.about"), "/about#author": t("about.author.heading") } as Record<string, string>)[item.href] : item.label}</span>
                </Command.Item>
              ))}
            </Command.Group>
            <Command.Group
              heading={t("palette.groupCases")}
              className="mt-2 px-2 py-1 text-[11px] font-medium text-[var(--muted)]"
            >
              {FICTIONAL_PRODUCTS.map((item) => (
                <Command.Item
                  key={item.id}
                  value={`${item.name} ${item.brand} ${item.retailer} ${item.category} ${item.id}`}
                  onSelect={() => navigate(`/products/${item.id}`)}
                  className="flex min-h-[44px] cursor-pointer items-center justify-between gap-2 rounded-[2px] px-2.5 py-2 text-sm text-[var(--ink)] aria-selected:bg-[var(--surface-2)] aria-selected:text-[var(--aqua-deep)]"
                >
                  <div className="min-w-0">
                    <span className="font-medium">{item.name}</span>
                    <span className="ml-2 text-xs text-[var(--muted)]">{item.retailer}</span>
                  </div>
                  <span className="num shrink-0 text-xs font-medium text-[var(--alert)]">
                    +{item.unit_price_inflation_pct.toFixed(1)}%
                  </span>
                </Command.Item>
              ))}
            </Command.Group>
          </Command.List>
        </Command>
    </BottomSheet>
  );
}
