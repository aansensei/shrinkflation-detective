"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { CommandPalette } from "@/components/CommandPalette";
import { Icon } from "@/components/Icon";
import { ThemeToggle } from "@/components/ThemeToggle";
import { withBasePath } from "@/lib/basePath";
import { DEFAULT_CASE_ORDER } from "@/mocks/sampleData";

const nav = [
  { href: "/", path: "/", hash: "", label: "Story" },
  { href: "/#shelf", path: "/", hash: "#shelf", label: "Shelf" },
  { href: "/wall", path: "/wall", hash: "", label: "Wall" },
  { href: `/products/${DEFAULT_CASE_ORDER[0].id}`, path: "/products", hash: "", label: "Cases" },
  { href: "/play#receipt", path: "/play", hash: "", label: "Receipt" },
  { href: "/about", path: "/about", hash: "", label: "About" },
] as const;

export function Header() {
  const pathname = usePathname().replace(/\/$/, "") || "/";
  const [hash, setHash] = useState("");
  const [hidden, setHidden] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);

  useEffect(() => {
    function syncHash() { setHash(window.location.hash); }
    syncHash();
    window.addEventListener("hashchange", syncHash);
    window.addEventListener("popstate", syncHash);
    window.addEventListener("sd-section", syncHash);
    return () => {
      window.removeEventListener("hashchange", syncHash);
      window.removeEventListener("popstate", syncHash);
      window.removeEventListener("sd-section", syncHash);
    };
  }, [pathname]);

  useEffect(() => {
    let previous = Math.max(0, window.scrollY);
    let frame = 0;
    function update() {
      frame = 0;
      const top = Math.max(0, window.scrollY);
      if (top < 64) setHidden(false);
      else if (Math.abs(top - previous) >= 5) setHidden(top > previous);
      previous = top;
    }
    function schedule() { if (!frame) frame = requestAnimationFrame(update); }
    window.addEventListener("scroll", schedule, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule);
    };
  }, []);

  const links = nav.map(({ href, path, hash: target, label }) => {
    const isActive = path === "/"
      ? pathname === "/" && (target ? hash === target : hash !== "#shelf")
      : pathname === path || pathname.startsWith(`${path}/`);
    return <Link key={href} href={href} aria-current={isActive ? "page" : undefined}
      onClick={() => { if (path === pathname) setHash(target); }}>{label}</Link>;
  });

  return <>
    <header className="site-head" data-hidden={hidden}>
      <div className="site-head-row">
        <Link href="/" className="flex min-h-[44px] shrink-0 items-center"
          aria-label="Shrinkflation Detective home">
          <img src={withBasePath("/brand/lockup-horizontal-light.svg")} alt="" width={168} height={44}
            className="brand-logo-light h-10 w-[153px] sm:h-11 sm:w-[168px]" />
          <img src={withBasePath("/brand/lockup-horizontal-dark.svg")} alt="" width={168} height={44}
            className="brand-logo-dark h-10 w-[153px] sm:h-11 sm:w-[168px]" />
        </Link>
        <nav className="head-navigation" aria-label="Primary navigation">{links}</nav>
        <div className="flex shrink-0 items-center gap-1.5">
          <ThemeToggle />
          <button type="button" onClick={() => setPaletteOpen(true)}
            className="btn-flat min-w-[44px] justify-center px-2.5" aria-label="Open a case">
            <Icon name="search" size={16} />
            <span className="hidden lg:inline">Open a case</span>
            <kbd className="keyboard-hint num hidden lg:inline">Ctrl+K</kbd>
          </button>
        </div>
      </div>
    </header>
    <nav className="phone-navigation" aria-label="Primary navigation">{links}</nav>
    <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
  </>;
}
