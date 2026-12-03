"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type MouseEvent,
  type ReactNode,
} from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import {
  formatDate,
  formatNumber,
  formatPercent,
  formatSignedUsd,
  formatUnitPrice,
  formatUsd,
  formatUtcTimestamp,
  formatVnd,
} from "./format";
import { getProductDescription, t, translateCategory, tRich } from "./index";
import {
  localizePath,
  resolveLocaleFromPath,
  switchLocaleHref,
  writeStoredLocale,
} from "./routes";
import { DEFAULT_LOCALE, type Locale, type TranslationKey, type TranslationParams } from "./types";

interface I18nContextValue {
  locale: Locale;
  t: (key: TranslationKey, params?: TranslationParams) => string;
  tRich: (key: TranslationKey, values: Record<string, ReactNode>) => ReactNode[];
  href: (path: string) => string;
  switchHref: (targetLocale: Locale, overrideSearch?: string, overrideHash?: string) => string;
  formatUsd: (amount: number, decimals?: number) => string;
  formatSignedUsd: (amount: number, decimals?: number) => string;
  formatUnitPrice: (amount: number, unitLabel: string, decimals?: number) => string;
  formatVnd: (amount: number) => string;
  formatNumber: (value: number, options?: Intl.NumberFormatOptions) => string;
  formatPercent: (value: number, options?: { decimals?: number; signed?: boolean }) => string;
  formatDate: (isoDate: string, options?: Intl.DateTimeFormatOptions) => string;
  formatUtcTimestamp: (isoUtc: string) => string;
  translateCategory: (rawCategory: string) => string;
  getProductDescription: (productId: string) => string | null;
}

function buildContextValue(locale: Locale, currentPathname: string): I18nContextValue {
  return {
    locale,
    t: (key, params) => t(locale, key, params),
    tRich: (key, values) => tRich(locale, key, values),
    href: (path) => localizePath(path, locale),
    switchHref: (targetLocale, overrideSearch = "", overrideHash = "") =>
      switchLocaleHref(currentPathname, overrideSearch, overrideHash, targetLocale),
    formatUsd: (amount, decimals) => formatUsd(amount, locale, decimals),
    formatSignedUsd: (amount, decimals) => formatSignedUsd(amount, locale, decimals),
    formatUnitPrice: (amount, unitLabel, decimals) =>
      formatUnitPrice(amount, unitLabel, locale, decimals),
    formatVnd: (amount) => formatVnd(amount, locale),
    formatNumber: (value, options) => formatNumber(value, locale, options),
    formatPercent: (value, options) => formatPercent(value, locale, options),
    formatDate: (isoDate, options) => formatDate(isoDate, locale, options),
    formatUtcTimestamp: (isoUtc) => formatUtcTimestamp(isoUtc, locale),
    translateCategory: (rawCategory) => translateCategory(locale, rawCategory),
    getProductDescription: (productId) => getProductDescription(locale, productId),
  };
}

const DEFAULT_CONTEXT = buildContextValue(DEFAULT_LOCALE, "/");
const I18nContext = createContext<I18nContextValue>(DEFAULT_CONTEXT);

interface I18nProviderProps {
  locale?: Locale;
  children: ReactNode;
}

export function I18nProvider({ locale: explicitLocale, children }: I18nProviderProps) {
  const pathname = usePathname() || "/";
  const activeLocale = explicitLocale ?? resolveLocaleFromPath(pathname);

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.lang = activeLocale;
    }
  }, [activeLocale]);

  const value = useMemo(
    () => buildContextValue(activeLocale, pathname),
    [activeLocale, pathname],
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  return useContext(I18nContext);
}

interface LanguageSwitchProps {
  className?: string;
  compact?: boolean;
  onSwitch?: (nextLocale: Locale) => void;
}

type DocumentWithTransition = Document & {
  startViewTransition?: (callback: () => void) => { finished: Promise<void> };
};

/**
 * Accessible two-state `EN` / `VI` language switch (zero flags, >= 44 x 44 px per state).
 * Preserves current screen, query params (`?t=`, `?bowl=`, `?basket=`, `?retailer=`, etc.),
 * section `#hash`, and active light/dark theme without flashing.
 */
export function LanguageSwitch({
  className = "",
  compact = false,
  onSwitch,
}: LanguageSwitchProps) {
  const { locale, t: tr } = useI18n();
  const pathname = usePathname() || "/";
  const router = useRouter();
  const reducedMotion = useReducedMotion();
  const [locationSuffix, setLocationSuffix] = useState<{ search: string; hash: string }>({
    search: "",
    hash: "",
  });

  useEffect(() => {
    const syncLocation = () => {
      setLocationSuffix({
        search: window.location.search || "",
        hash: window.location.hash || "",
      });
    };
    syncLocation();
    window.addEventListener("popstate", syncLocation);
    window.addEventListener("hashchange", syncLocation);
    return () => {
      window.removeEventListener("popstate", syncLocation);
      window.removeEventListener("hashchange", syncLocation);
    };
  }, [pathname]);

  const enHref = useMemo(
    () => switchLocaleHref(pathname, locationSuffix.search, locationSuffix.hash, "en"),
    [pathname, locationSuffix.search, locationSuffix.hash],
  );
  const viHref = useMemo(
    () => switchLocaleHref(pathname, locationSuffix.search, locationSuffix.hash, "vi"),
    [pathname, locationSuffix.search, locationSuffix.hash],
  );

  const handleLocaleClick = useCallback(
    (event: MouseEvent<HTMLAnchorElement>, targetLocale: Locale) => {
      if (targetLocale === locale) {
        event.preventDefault();
        return;
      }

      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
        writeStoredLocale(targetLocale);
        return;
      }

      event.preventDefault();
      writeStoredLocale(targetLocale);
      onSwitch?.(targetLocale);

      if (typeof document !== "undefined") {
        document.documentElement.lang = targetLocale;
      }

      // Read live window.location so replaceState updates (?bowl=, ?basket=, ?t=) are preserved.
      const liveSearch =
        typeof window !== "undefined" ? window.location.search : locationSuffix.search;
      const liveHash =
        typeof window !== "undefined" ? window.location.hash : locationSuffix.hash;
      const targetHref = switchLocaleHref(pathname, liveSearch, liveHash, targetLocale);

      const doc = typeof document !== "undefined" ? (document as DocumentWithTransition) : null;
      if (doc?.startViewTransition && !reducedMotion) {
        doc.startViewTransition(() => {
          router.push(targetHref);
        });
      } else {
        router.push(targetHref);
      }
    },
    [locale, locationSuffix.hash, locationSuffix.search, onSwitch, pathname, reducedMotion, router],
  );

  const options: Array<{
    target: Locale;
    code: string;
    ariaLabel: string;
    href: string;
  }> = [
    {
      target: "en",
      code: tr("lang.enShort"),
      ariaLabel: tr("lang.switchToEn"),
      href: enHref,
    },
    {
      target: "vi",
      code: tr("lang.viShort"),
      ariaLabel: tr("lang.switchToVi"),
      href: viHref,
    },
  ];

  return (
    <div
      role="group"
      aria-label={tr("lang.switchAria")}
      className={`inline-flex items-stretch overflow-hidden rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface)] ${className}`}
    >
      {options.map((option, idx) => {
        const isActive = locale === option.target;
        return (
          <Link
            key={option.target}
            href={option.href}
            hrefLang={option.target}
            lang={option.target}
            onClick={(event) => handleLocaleClick(event, option.target)}
            aria-label={option.ariaLabel}
            aria-current={isActive ? "true" : undefined}
            className={`num inline-flex min-h-[44px] min-w-[44px] items-center justify-center text-xs tracking-wide transition-colors duration-[var(--dur-fast)] ease-[var(--ease-ui)] focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[var(--aqua-deep)] ${
              idx > 0 ? "border-l border-[var(--hairline-strong)]" : ""
            } ${compact ? "px-2" : "px-2.5"} ${
              isActive
                ? "bg-[var(--surface-2)] font-semibold text-[var(--aqua-deep)]"
                : "bg-[var(--surface)] font-medium text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--ink)]"
            }`}
          >
            {option.code}
          </Link>
        );
      })}
    </div>
  );
}
