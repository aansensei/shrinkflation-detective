import type { Metadata } from "next";
import { BASE_PATH, withBasePath } from "@/lib/basePath";
import { DEFAULT_LOCALE, type Locale } from "./types";

export const LANG_STORAGE_KEY = "sd-lang";
export const LANG_CHANGE_EVENT = "sd-lang-change";

const EXTERNAL_PREFIXES = ["http://", "https://", "mailto:", "tel:", "data:"];

function isExternalHref(path: string): boolean {
  return EXTERNAL_PREFIXES.some((prefix) => path.startsWith(prefix));
}

/**
 * Removes the configured Next.js basePath prefix (if present) and ensures a leading slash.
 */
export function stripBasePath(pathname: string): string {
  if (!pathname) return "/";
  let cleaned = pathname.trim();
  if (!cleaned.startsWith("/")) {
    cleaned = `/${cleaned}`;
  }
  if (BASE_PATH) {
    if (cleaned === BASE_PATH || cleaned === `${BASE_PATH}/`) {
      return "/";
    }
    if (cleaned.startsWith(`${BASE_PATH}/`)) {
      cleaned = cleaned.slice(BASE_PATH.length) || "/";
    }
  }
  return cleaned;
}

/**
 * Resolves the active locale from an app route or full pathname (`"vi"` under `/vi/...`, `"en"` otherwise).
 */
export function resolveLocaleFromPath(pathname: string | null | undefined): Locale {
  if (!pathname) return DEFAULT_LOCALE;
  const appPath = stripBasePath(pathname);
  if (appPath === "/vi" || appPath.startsWith("/vi/")) {
    return "vi";
  }
  return "en";
}

/**
 * Removes any leading `/vi` locale segment and normalizes trailing slashes to a clean English route.
 */
export function stripLocalePrefix(pathname: string): string {
  const appPath = stripBasePath(pathname);
  let unlocalized = appPath;
  if (appPath === "/vi" || appPath === "/vi/") {
    unlocalized = "/";
  } else if (appPath.startsWith("/vi/")) {
    unlocalized = appPath.slice(3) || "/";
  }
  if (unlocalized.length > 1 && unlocalized.endsWith("/")) {
    unlocalized = unlocalized.slice(0, -1);
  }
  return unlocalized || "/";
}

/**
 * Localizes an internal route path (preserving `?query` and `#hash`) for Next.js Link/router.push.
 * Returns routes without `basePath` because Next.js prepends `basePath` automatically.
 */
export function localizePath(path: string, locale: Locale): string {
  if (!path) return locale === "vi" ? "/vi" : "/";
  if (isExternalHref(path) || path.startsWith("#")) {
    return path;
  }

  const hashIdx = path.indexOf("#");
  const hash = hashIdx >= 0 ? path.slice(hashIdx) : "";
  const beforeHash = hashIdx >= 0 ? path.slice(0, hashIdx) : path;

  const queryIdx = beforeHash.indexOf("?");
  const search = queryIdx >= 0 ? beforeHash.slice(queryIdx) : "";
  const rawPathname = queryIdx >= 0 ? beforeHash.slice(0, queryIdx) : beforeHash;

  const baseRoute = stripLocalePrefix(rawPathname || "/");
  const localizedPathname =
    locale === "vi" ? (baseRoute === "/" ? "/vi" : `/vi${baseRoute}`) : baseRoute;

  return `${localizedPathname}${search}${hash}`;
}

/**
 * Computes the target href for switching languages while preserving exact screen,
 * query params (`?t=`, `?bowl=`, `?basket=`, `?retailer=`, etc.), and `#hash`.
 */
export function switchLocaleHref(
  pathname: string,
  search: string,
  hash: string,
  targetLocale: Locale,
): string {
  const cleanSearch = search ? (search.startsWith("?") ? search : `?${search}`) : "";
  const cleanHash = hash ? (hash.startsWith("#") ? hash : `#${hash}`) : "";
  const baseRoute = stripLocalePrefix(pathname || "/");
  const localizedPathname =
    targetLocale === "vi" ? (baseRoute === "/" ? "/vi" : `/vi${baseRoute}`) : baseRoute;
  return `${localizedPathname}${cleanSearch}${cleanHash}`;
}

/**
 * Builds Next.js `Metadata["alternates"]` (`canonical` and `hreflang`) for a route.
 */
export function buildLocaleAlternates(
  path: string,
  locale: Locale,
): NonNullable<Metadata["alternates"]> {
  const enRoute = withBasePath(localizePath(path, "en"));
  const viRoute = withBasePath(localizePath(path, "vi"));
  return {
    canonical: locale === "vi" ? viRoute : enRoute,
    languages: {
      en: enRoute,
      vi: viRoute,
      "x-default": enRoute,
    },
  };
}

export function readStoredLocale(): Locale | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(LANG_STORAGE_KEY);
    if (raw === "en" || raw === "vi") return raw;
  } catch {
    // Private browsing or blocked storage falls back to route/default locale.
  }
  return null;
}

export function writeStoredLocale(locale: Locale): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(LANG_STORAGE_KEY, locale);
  } catch {
    // Ignore storage errors in restricted environments.
  }
  window.dispatchEvent(new CustomEvent<Locale>(LANG_CHANGE_EVENT, { detail: locale }));
}

export function resolvePreferredLocale(fallback: Locale = DEFAULT_LOCALE): Locale {
  return readStoredLocale() ?? fallback;
}
