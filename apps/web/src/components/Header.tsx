"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { CommandPalette } from "@/components/CommandPalette";
import { Icon } from "@/components/Icon";

const NAV_LINKS = [
  { href: "/", label: "Wall of Shame" },
  { href: "/products/sku-nv-001", label: "Buy/Wait Inspector" },
  { href: "/macro-health", label: "Macro & MLOps" },
  { href: "/history", label: "Price History" },
];

export function Header() {
  const pathname = usePathname();
  const [paletteOpen, setPaletteOpen] = useState(false);

  return (
    <>
      <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--bg)]">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-3 px-4">
          <Link
            href="/"
            className="flex items-center shrink-0 focus-visible:outline-1 focus-visible:outline-[var(--accent)]"
            aria-label="Shrinkflation Detective home"
          >
            <img
              src="/brand/lockup-horizontal-dark.svg"
              alt="Shrinkflation Detective"
              width={160}
              height={32}
              className="brand-lockup-desktop h-8 w-[160px] object-contain"
            />
            <img
              src="/brand/symbol-32.svg"
              alt="Shrinkflation Detective"
              width={32}
              height={32}
              className="brand-symbol-mobile h-8 w-8 object-contain"
            />
          </Link>

          <nav aria-label="Primary navigation" className="hidden items-center gap-1 md:flex">
            {NAV_LINKS.map((item) => {
              const active =
                item.href === "/"
                  ? pathname === "/"
                  : pathname.startsWith(item.href.split("/").slice(0, 2).join("/"));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`rounded-[2px] border px-3 py-1.5 text-xs font-medium transition-colors ${
                    active
                      ? "border-[var(--accent)] bg-[var(--surface)] text-[var(--accent)]"
                      : "border-transparent text-[var(--text-muted)] hover:border-[var(--border)] hover:text-[var(--text)]"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="btn-flat shrink-0"
            aria-label="Open command search"
          >
            <Icon name="search" size={16} />
            <span className="hidden sm:inline text-[var(--text-muted)]">Search SKUs</span>
            <kbd className="num rounded-[2px] border border-[var(--border)] bg-[var(--bg)] px-1.5 py-0.5 text-[11px] text-[var(--accent)]">
              Ctrl+K
            </kbd>
          </button>
        </div>

        <nav
          aria-label="Mobile navigation"
          className="flex items-center gap-1 overflow-x-auto border-t border-[var(--border)] px-4 py-1.5 md:hidden"
        >
          {NAV_LINKS.map((item) => {
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname.startsWith(item.href.split("/").slice(0, 2).join("/"));
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`shrink-0 rounded-[2px] border px-2.5 py-1 text-xs ${
                  active
                    ? "border-[var(--accent)] bg-[var(--surface)] text-[var(--accent)]"
                    : "border-transparent text-[var(--text-muted)]"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </header>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </>
  );
}
