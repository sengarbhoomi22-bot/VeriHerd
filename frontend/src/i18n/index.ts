/**
 * Internationalization (i18n) system for VeriHerd
 * Supports English, Hindi, and Marathi
 */

import type { Language, LanguageOption, TranslationKeys } from "./types";
import { en } from "./translations/en";
import { hi } from "./translations/hi";
import { mr } from "./translations/mr";

/**
 * Available languages with display labels
 */
export const LANGUAGES: LanguageOption[] = [
  { code: "en", label: "English", nativeLabel: "English" },
  { code: "hi", label: "Hindi", nativeLabel: "हिन्दी" },
  { code: "mr", label: "Marathi", nativeLabel: "मराठी" },
];

/**
 * Default language
 */
export const DEFAULT_LANGUAGE: Language = "en";

/**
 * Translation dictionaries
 */
const translations: Record<Language, TranslationKeys> = {
  en,
  hi,
  mr,
};

/**
 * Get translations for a specific language
 */
export function getTranslations(language: Language): TranslationKeys {
  return translations[language] || translations[DEFAULT_LANGUAGE];
}

/**
 * Check if a language code is valid
 */
export function isValidLanguage(code: string): code is Language {
  return ["en", "hi", "mr"].includes(code);
}

/**
 * Get language option by code
 */
export function getLanguageOption(code: Language): LanguageOption {
  return LANGUAGES.find((lang) => lang.code === code) || LANGUAGES[0];
}

/**
 * Locale mapping for date/number formatting
 */
export const LOCALE_MAP: Record<Language, string> = {
  en: "en-IN",
  hi: "hi-IN",
  mr: "mr-IN",
};

/**
 * Get locale string for a language
 */
export function getLocale(language: Language): string {
  return LOCALE_MAP[language];
}

// Re-export hooks from language context for convenience
export { useLanguage, useTranslations } from "../contexts/language-context";

/**
 * Format date according to language locale
 */
export function formatDate(
  date: Date | string | number,
  language: Language,
  options?: Intl.DateTimeFormatOptions
): string {
  const dateObj = typeof date === "string" || typeof date === "number" 
    ? new Date(date) 
    : date;
  
  const locale = getLocale(language);
  const defaultOptions: Intl.DateTimeFormatOptions = {
    year: "numeric",
    month: "short",
    day: "numeric",
    ...options,
  };
  
  return new Intl.DateTimeFormat(locale, defaultOptions).format(dateObj);
}

/**
 * Format number according to language locale
 */
export function formatNumber(
  value: number,
  language: Language,
  options?: Intl.NumberFormatOptions
): string {
  const locale = getLocale(language);
  return new Intl.NumberFormat(locale, options).format(value);
}

/**
 * Format currency according to language locale
 */
export function formatCurrency(
  value: number,
  language: Language,
  currency: string = "INR"
): string {
  const locale = getLocale(language);
  return new Intl.NumberFormat(locale, {
    style: "currency",
    currency,
  }).format(value);
}

/**
 * Format relative time (e.g., "2 hours ago")
 */
export function formatRelativeTime(
  date: Date | string | number,
  language: Language
): string {
  const dateObj = typeof date === "string" || typeof date === "number"
    ? new Date(date)
    : date;
  
  const now = new Date();
  const diff = now.getTime() - dateObj.getTime();
  const seconds = Math.floor(diff / 1000);
  const minutes = Math.floor(seconds / 60);
  const hours = Math.floor(minutes / 60);
  const days = Math.floor(hours / 24);
  
  const locale = getLocale(language);
  const rtf = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  
  if (days > 0) {
    return rtf.format(-days, "day");
  } else if (hours > 0) {
    return rtf.format(-hours, "hour");
  } else if (minutes > 0) {
    return rtf.format(-minutes, "minute");
  } else {
    return rtf.format(-seconds, "second");
  }
}

// Re-export dynamic presentation-layer label formatters
export {
  formatSpeciesLabel,
  formatSexLabel,
  formatBreedLabel,
  formatRoleLabel,
  formatHousingTypeLabel,
  formatDynamicStatusLabel,
  formatWelfarePrincipleLabel,
  formatBehaviorLabel,
} from "./dynamic-labels";

// Re-export types
export type { Language, LanguageOption, TranslationKeys } from "./types";
