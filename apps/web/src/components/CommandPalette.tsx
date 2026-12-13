"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Command } from "cmdk";
import { BottomSheet } from "@/components/BottomSheet";
import { useI18n } from "@/i18n/context";
import { Icon } from "@/components/Icon";

export const OPEN_PALETTE_EVENT = "sd-open-palette";

interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const ROUTE_ITEMS = [
  { label: "nav.overview", href: "/" },
  { label: "nav.finding", href: "/findings" },
  { label: "footer.link.history", href: "/history" },
  { label: "nav.method", href: "/method" },
  { label: "nav.compare", href: "/shop" },
  { label: "nav.shopTools", href: "/shop/tools" },
  { label: "footer.link.macro", href: "/macro-health" },
  { label: "real.examples", href: "/examples" },
  { label: "real.nav.games", href: "/play" },
  { label: "nav.about", href: "/about" },
] as const;

export function CommandPalette({ open, onOpenChange }: CommandPaletteProps) {
  const router = useRouter();
  const { t, href: localizedHref } = useI18n();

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
                  value={`${t(item.label)} ${item.href}`}
                  onSelect={() => navigate(item.href)}
                  className="flex min-h-[44px] cursor-pointer items-center justify-between gap-2 rounded-[2px] px-2.5 py-2 text-sm text-[var(--ink)] aria-selected:bg-[var(--surface-2)] aria-selected:text-[var(--aqua-deep)]"
                >
                  <span>{t(item.label)}</span>
                </Command.Item>
              ))}
            </Command.Group>

          </Command.List>
        </Command>
    </BottomSheet>
  );
}
