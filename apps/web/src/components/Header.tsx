"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { CommandPalette } from "@/components/CommandPalette";
import { Icon } from "@/components/Icon";
import { ThemeToggle } from "@/components/ThemeToggle";
import { withBasePath } from "@/lib/basePath";

const NAV_LINKS = [
  { href: "/", label: "Story", matchPrefix: "/" },
  { href: "/#shelf", label: "Shelf", matchPrefix: "/#shelf" },
  { href: "/wall", label: "Wall", matchPrefix: "/wall" },
  { href: "/products/sku-nv-001", label: "Cases", matchPrefix: "/products" },
  { href: "/play#receipt", label: "Receipt", matchPrefix: "/play" },
  { href: "/about", label: "About", matchPrefix: "/about" },
] as const;

function isNavActive(pathname: string, matchPrefix: string): boolean {
  if (matchPrefix === "/") return pathname === "/";
  if (matchPrefix === "/#shelf") return false;
  return pathname === matchPrefix || pathname.startsWith(`${matchPrefix}/`);
}

export function Header() {
  const pathname = usePathname();
  const [paletteOpen, setPaletteOpen] = useState(false);

  return (
    <>
      <header className="sticky top-0 z-30 border-b border-[var(--hairline)] bg-[var(--bg)]">
        <div className="mx-auto flex min-h-14 max-w-7xl items-center justify-between gap-3 px-4 py-1.5">
          <Link
            href="/"
            className="flex min-h-[44px] shrink-0 items-center pr-3 focus-visible:outline-2 focus-visible:outline-[var(--aqua-deep)]"
            aria-label="Shrinkflation Detective home"
          >
            <img
              src={withBasePath("/brand/lockup-horizontal-light.svg")}
              alt="Shrinkflation Detective"
              width={160}
              height={32}
              className="brand-lockup-desktop brand-logo-light h-8 w-[160px] object-contain"
            />
            <img
              src={withBasePath("/brand/lockup-horizontal-dark.svg")}
              alt="Shrinkflation Detective"
              width={160}
              height={32}
              className="brand-lockup-desktop brand-logo-dark h-8 w-[160px] object-contain"
            />
            <img
              src={withBasePath("/brand/symbol-light.svg")}
              alt="Shrinkflation Detective"
              width={32}
              height={32}
              className="brand-symbol-mobile brand-logo-light h-8 w-8 object-contain"
            />
            <img
              src={withBasePath("/brand/symbol-dark.svg")}
              alt="Shrinkflation Detective"
              width={32}
              height={32}
              className="brand-symbol-mobile brand-logo-dark h-8 w-8 object-contain"
            />
          </Link>

          <nav aria-label="Primary navigation" className="hidden items-center gap-1 lg:flex">
            {NAV_LINKS.map((item) => {
              const active = isNavActive(pathname, item.matchPrefix);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`inline-flex min-h-[44px] items-center border-b-2 px-3 text-[13px] transition-colors ${
                    active
                      ? "border-[var(--aqua-deep)] font-semibold text-[var(--aqua-deep)]"
                      : "border-transparent font-medium text-[var(--muted)] hover:text-[var(--ink)]"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <div className="flex shrink-0 items-center gap-2">
            <ThemeToggle />
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="btn-flat shrink-0"
              aria-label="Open a case (Ctrl+K)"
            >
              <Icon name="search" size={16} />
              <span>Open a case</span>
              <kbd className="num hidden rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-1.5 py-0.5 text-[11px] text-[var(--aqua-deep)] sm:inline">
                Ctrl+K
              </kbd>
            </button>
          </div>
        </div>

        <nav
          aria-label="Compact navigation"
          className="flex flex-wrap items-center gap-x-1 gap-y-0.5 border-t border-[var(--hairline)] px-4 py-1 lg:hidden"
        >
          {NAV_LINKS.map((item) => {
            const active = isNavActive(pathname, item.matchPrefix);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`inline-flex min-h-[44px] items-center border-b-2 px-2.5 text-xs ${
                  active
                    ? "border-[var(--aqua-deep)] font-semibold text-[var(--aqua-deep)]"
                    : "border-transparent font-medium text-[var(--muted)] hover:text-[var(--ink)]"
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
