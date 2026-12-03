import { createElement, Fragment, type ReactNode } from "react";
import en from "./en.json";
import vi from "./vi.json";
import type { Dictionary, Locale, TranslationKey, TranslationParams } from "./types";

const DICTIONARIES: Record<Locale, Dictionary> = {
  en,
  vi,
};

const PLACEHOLDER_SPLIT_RE = /(\{[a-zA-Z0-9_]+\})/g;
const PLACEHOLDER_NAME_RE = /^\{([a-zA-Z0-9_]+)\}$/;

export function getDictionary(locale: Locale): Dictionary {
  return DICTIONARIES[locale] ?? DICTIONARIES.en;
}

/**
 * Looks up a translation key for the given locale and interpolates `{name}` placeholders.
 */
export function t(locale: Locale, key: TranslationKey, params?: TranslationParams): string {
  const dict = getDictionary(locale);
  const template = dict[key] ?? DICTIONARIES.en[key];
  if (!params) return template;

  return template.replace(PLACEHOLDER_SPLIT_RE, (token) => {
    const match = token.match(PLACEHOLDER_NAME_RE);
    if (!match) return token;
    const name = match[1];
    if (name in params && params[name] !== undefined) {
      return String(params[name]);
    }
    return token;
  });
}

/**
 * Interpolates React nodes into `{name}` placeholders so rich inline markup
 * preserves natural word order across English and Vietnamese without fragment gluing.
 */
export function tRich(
  locale: Locale,
  key: TranslationKey,
  values: Record<string, ReactNode>,
): ReactNode[] {
  const dict = getDictionary(locale);
  const template = dict[key] ?? DICTIONARIES.en[key];
  const segments = template.split(PLACEHOLDER_SPLIT_RE);

  return segments
    .filter((segment) => segment.length > 0)
    .map((segment, index) => {
      const match = segment.match(PLACEHOLDER_NAME_RE);
      if (!match) return segment;
      const name = match[1];
      if (!(name in values)) return segment;
      return createElement(Fragment, { key: `${name}-${index}` }, values[name]);
    });
}

const CATEGORY_KEY_MAP: Record<string, TranslationKey> = {
  snacks: "category.snacks",
  dairy: "category.dairy",
  household: "category.household",
  beverages: "category.beverages",
  "personal care": "category.personalCare",
};

export function translateCategory(locale: Locale, rawCategory: string): string {
  const key = CATEGORY_KEY_MAP[rawCategory.trim().toLowerCase()];
  return key ? t(locale, key) : rawCategory;
}

const PRODUCT_DESC_KEY_MAP: Record<string, TranslationKey> = {
  "sku-nv-001": "product.sku-nv-001.desc",
  "sku-hl-002": "product.sku-hl-002.desc",
  "sku-cf-003": "product.sku-cf-003.desc",
  "sku-br-004": "product.sku-br-004.desc",
  "sku-md-005": "product.sku-md-005.desc",
  "sku-sr-006": "product.sku-sr-006.desc",
  "sku-al-007": "product.sku-al-007.desc",
  "sku-cr-008": "product.sku-cr-008.desc",
};

export function getProductDescription(locale: Locale, productId: string): string | null {
  const key = PRODUCT_DESC_KEY_MAP[productId];
  return key ? t(locale, key) : null;
}

export * from "./types";
export * from "./format";
export * from "./routes";
