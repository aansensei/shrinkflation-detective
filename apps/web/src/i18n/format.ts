import type { Locale } from "./types";

const INTL_LOCALE: Record<Locale, string> = {
  en: "en-US",
  vi: "vi-VN",
};

export function getIntlLocale(locale: Locale): string {
  return INTL_LOCALE[locale];
}

/**
 * Normalizes unit labels from the API/sample schema (`"$/oz"`, `"$/ml"`, `"$/count"`)
 * into clean per-unit suffixes (`"/oz"`, `"/ml"`, `"/count"`) so formatted prices
 * never repeat the currency symbol (`$0.5871 /oz`, never `$0.5871 $/oz`).
 */
export function normalizeUnitSuffix(rawUnitLabel: string): string {
  const trimmed = rawUnitLabel.trim();
  if (!trimmed) return "/unit";
  const withoutCurrency = trimmed.replace(/^\$\s*/, "").trim();
  if (!withoutCurrency) return "/unit";
  return withoutCurrency.startsWith("/") ? withoutCurrency : `/${withoutCurrency}`;
}

/**
 * Formats USD amounts using Intl without currency conversion.
 */
export function formatUsd(amount: number, locale: Locale, decimals = 2): string {
  return new Intl.NumberFormat(getIntlLocale(locale), {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(amount);
}

/**
 * Formats a signed USD delta (e.g. `+$0.0617` or `-$0.0029`) without currency conversion.
 */
export function formatSignedUsd(amount: number, locale: Locale, decimals = 4): string {
  const factor = 10 ** decimals;
  const rounded = Math.round(amount * factor) / factor;
  const sign = rounded < 0 ? "-" : "+";
  const formatted = formatUsd(Math.abs(rounded), locale, decimals);
  return `${sign}${formatted}`;
}

/**
 * Shared unit-price formatter pairing a USD figure with its normalized unit suffix
 * (e.g. `$0.5871 /oz`, `$0.0029 /ml`, `$0.0600 /count`, never `$0.5871 $/oz`).
 */
export function formatUnitPrice(
  amount: number,
  unitLabel: string,
  locale: Locale,
  decimals = 4,
): string {
  return `${formatUsd(amount, locale, decimals)} ${normalizeUnitSuffix(unitLabel)}`;
}

/**
 * Formats Vietnamese Dong amounts for the Ho Chi Minh City opening observation
 * using Intl grouping without converting currencies.
 */
export function formatVnd(amount: number, locale: Locale): string {
  const formatted = new Intl.NumberFormat(getIntlLocale(locale), {
    maximumFractionDigits: 0,
  }).format(Math.round(amount));
  return `${formatted} VND`;
}

export function formatNumber(
  value: number,
  locale: Locale,
  options?: Intl.NumberFormatOptions,
): string {
  return new Intl.NumberFormat(getIntlLocale(locale), options).format(value);
}

export function formatPercent(
  value: number,
  locale: Locale,
  options?: { decimals?: number; signed?: boolean },
): string {
  const decimals = options?.decimals ?? 1;
  const signed = options?.signed ?? false;
  const absFormatted = new Intl.NumberFormat(getIntlLocale(locale), {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(Math.abs(value));
  const prefix = value < 0 ? "-" : signed && value > 0 ? "+" : signed && value === 0 ? "+" : "";
  return `${prefix}${absFormatted}%`;
}

export function formatDate(
  isoDate: string,
  locale: Locale,
  options?: Intl.DateTimeFormatOptions,
): string {
  const parsed = /^\d{4}-\d{2}-\d{2}$/.test(isoDate)
    ? new Date(`${isoDate}T00:00:00Z`)
    : new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return new Intl.DateTimeFormat(getIntlLocale(locale), {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
    ...options,
  }).format(parsed);
}

export function formatUtcTimestamp(isoUtc: string, locale: Locale): string {
  const parsed = new Date(isoUtc);
  if (Number.isNaN(parsed.getTime())) return isoUtc;
  const formatted = new Intl.DateTimeFormat(getIntlLocale(locale), {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "UTC",
  }).format(parsed);
  return `${formatted} UTC`;
}
