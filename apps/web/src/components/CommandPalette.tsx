"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Command } from "cmdk";
import { Icon } from "@/components/Icon";
import { FICTIONAL_PRODUCTS } from "@/mocks/sampleData";

interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CommandPalette({ open, onOpenChange }: CommandPaletteProps) {
  const router = useRouter();

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        onOpenChange(!open);
      } else if (event.key === "Escape" && open) {
        onOpenChange(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onOpenChange]);

  if (!open) return null;

  function navigate(href: string) {
    onOpenChange(false);
    router.push(href);
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/75 p-4 pt-20"
      role="dialog"
      aria-modal="true"
      aria-label="Global command search"
      onClick={() => onOpenChange(false)}
    >
      <div
        className="w-full max-w-xl rounded-[4px] border border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)]"
        onClick={(e) => e.stopPropagation()}
      >
        <Command label="Search SKUs and views">
          <div className="flex items-center gap-2 border-b border-[var(--border)] px-3 py-2.5">
            <Icon name="search" size={16} className="text-[var(--text-muted)]" />
            <Command.Input
              autoFocus
              placeholder="Search SKU, brand, retailer, or jump to view..."
              className="w-full bg-transparent text-sm text-[var(--text)] placeholder:text-[var(--text-muted)] focus:outline-none"
            />
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              aria-label="Close command palette"
              className="btn-flat px-1.5 py-1"
            >
              <Icon name="close" size={16} />
            </button>
          </div>
          <Command.List className="max-h-80 overflow-y-auto p-2 text-sm">
            <Command.Empty className="px-3 py-6 text-center text-xs text-[var(--text-muted)]">
              No matching SKU or screen found.
            </Command.Empty>
            <Command.Group
              heading="Views"
              className="px-2 py-1 text-[11px] uppercase tracking-wider text-[var(--text-muted)]"
            >
              <Command.Item
                value="Wall of Shame table"
                onSelect={() => navigate("/")}
                className="flex cursor-pointer items-center justify-between rounded-[2px] px-2.5 py-2 text-sm text-[var(--text)] aria-selected:bg-[var(--bg)] aria-selected:text-[var(--accent)]"
              >
                <span>Shrinkflation Wall of Shame</span>
                <span className="num text-xs text-[var(--text-muted)]">/</span>
              </Command.Item>
              <Command.Item
                value="Macro CPI vs Real Shelf Inflation and MLOps Health"
                onSelect={() => navigate("/macro-health")}
                className="flex cursor-pointer items-center justify-between rounded-[2px] px-2.5 py-2 text-sm text-[var(--text)] aria-selected:bg-[var(--bg)] aria-selected:text-[var(--accent)]"
              >
                <span>Macro CPI vs Real Shelf Inflation and MLOps Health</span>
                <span className="num text-xs text-[var(--text-muted)]">/macro-health</span>
              </Command.Item>
            </Command.Group>
            <Command.Group
              heading="Products (Sample Catalog)"
              className="mt-2 px-2 py-1 text-[11px] uppercase tracking-wider text-[var(--text-muted)]"
            >
              {FICTIONAL_PRODUCTS.map((item) => (
                <Command.Item
                  key={item.id}
                  value={`${item.name} ${item.brand} ${item.retailer} ${item.category}`}
                  onSelect={() => navigate(`/products/${item.id}`)}
                  className="flex cursor-pointer items-center justify-between gap-2 rounded-[2px] px-2.5 py-2 text-sm text-[var(--text)] aria-selected:bg-[var(--bg)] aria-selected:text-[var(--accent)]"
                >
                  <div className="min-w-0 truncate">
                    <span className="font-medium">{item.name}</span>
                    <span className="ml-2 text-xs text-[var(--text-muted)]">{item.retailer}</span>
                  </div>
                  <span className="num shrink-0 text-xs text-[var(--alert)]">
                    +{item.unit_price_inflation_pct.toFixed(1)}%
                  </span>
                </Command.Item>
              ))}
            </Command.Group>
          </Command.List>
        </Command>
      </div>
    </div>
  );
}
