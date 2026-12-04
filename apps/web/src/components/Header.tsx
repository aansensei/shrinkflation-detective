"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { CommandPalette } from "@/components/CommandPalette";
import { Icon } from "@/components/Icon";
import { ThemeToggle } from "@/components/ThemeToggle";
import { withBasePath } from "@/lib/basePath";
import { LanguageSwitch, useI18n } from "@/i18n/context";
import { stripLocalePrefix } from "@/i18n/routes";
import { DEFAULT_CASE_ORDER } from "@/mocks/sampleData";

const nav = [
  { href: "/", path: "/", hash: "", label: "nav.story" },
  { href: "/#shelf", path: "/", hash: "#shelf", label: "nav.shelf" },
  { href: "/shop", path: "/shop", hash: "", label: "nav.realPrices" },
  { href: `/products/${DEFAULT_CASE_ORDER[0].id}`, path: "/products", hash: "", label: "nav.cases" },
  { href: "/play#receipt", path: "/play", hash: "", label: "nav.receipt" },
  { href: "/about", path: "/about", hash: "", label: "nav.about" },
] as const;

export function Header() {
  const pathname = stripLocalePrefix(usePathname());
  const { t, href: localizedHref } = useI18n();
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
    return <Link key={href} href={localizedHref(href)} aria-current={isActive ? "page" : undefined}
      onClick={() => { if (path === pathname) setHash(target); }}>{t(label)}</Link>;
  });

  return <>
    <header className="site-head" data-hidden={hidden}>
      <div className="site-head-row">
        <Link href={localizedHref("/")} className="flex min-h-[44px] shrink-0 items-center"
          aria-label={t("brand.homeAria")}>
          <img src={withBasePath("/brand/lockup-horizontal-light.svg")} alt="" width={168} height={44}
            className="brand-logo-light h-10 w-[100px] min-[375px]:w-[140px] sm:h-11 sm:w-[168px]" />
          <img src={withBasePath("/brand/lockup-horizontal-dark.svg")} alt="" width={168} height={44}
            className="brand-logo-dark h-10 w-[100px] min-[375px]:w-[140px] sm:h-11 sm:w-[168px]" />
        </Link>
        <nav className="head-navigation" aria-label={t("nav.primaryAria")}>{links}</nav>
        <div className="flex shrink-0 items-center gap-0 sm:gap-1.5">
          <LanguageSwitch compact />
          <ThemeToggle />
          <button type="button" onClick={() => setPaletteOpen(true)}
            className="btn-flat min-w-[44px] justify-center px-2.5" aria-label={t("palette.openButton")}>
            <Icon name="search" size={16} />
            <span className="hidden lg:inline">{t("palette.openButton")}</span>
            <kbd className="keyboard-hint num hidden lg:inline">Ctrl+K</kbd>
          </button>
        </div>
      </div>
    </header>
    <nav className="phone-navigation" aria-label={t("nav.primaryAria")}>{links}</nav>
    <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
  </>;
}
