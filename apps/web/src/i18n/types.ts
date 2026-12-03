import type en from "./en.json";
import type vi from "./vi.json";

export const SUPPORTED_LOCALES = ["en", "vi"] as const;
export type Locale = (typeof SUPPORTED_LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "en";

export type EnMessages = typeof en;
export type ViMessages = typeof vi;
export type TranslationKey = keyof EnMessages;
export type Dictionary = Record<TranslationKey, string>;

// Compile-time guard verifying en.json and vi.json declare identical string keys.
type AssertExactKeys<
  A extends Record<string, string>,
  B extends Record<string, string>,
> = keyof A extends keyof B ? (keyof B extends keyof A ? true : never) : never;

const _EN_VI_KEY_PARITY: AssertExactKeys<EnMessages, ViMessages> = true;
void _EN_VI_KEY_PARITY;

export type TranslationParamValue = string | number;
export type TranslationParams = Record<string, TranslationParamValue>;
