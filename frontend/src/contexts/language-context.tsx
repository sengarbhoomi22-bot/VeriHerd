"use client";

import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import type { Language, TranslationKeys } from "@/i18n/types";
import { 
  getTranslations, 
  DEFAULT_LANGUAGE, 
  isValidLanguage,
  formatDate as formatDateUtil,
  formatNumber as formatNumberUtil,
  formatCurrency as formatCurrencyUtil,
  formatRelativeTime as formatRelativeTimeUtil,
  getLocale,
} from "@/i18n";
import { BRAND } from "@/lib/brand";

interface LanguageContextValue {
  language: Language;
  setLanguage: (lang: Language) => void;
  t: TranslationKeys;
  locale: string;
  formatDate: (date: Date | string | number, options?: Intl.DateTimeFormatOptions) => string;
  formatNumber: (value: number, options?: Intl.NumberFormatOptions) => string;
  formatCurrency: (value: number, currency?: string) => string;
  formatRelativeTime: (date: Date | string | number) => string;
  isHydrated: boolean;
}

const LanguageContext = createContext<LanguageContextValue | undefined>(undefined);

const STORAGE_KEY = `${BRAND.storagePrefix}:language`;
const LEGACY_STORAGE_KEY = `${BRAND.legacyStoragePrefix}:language`;

/**
 * Get stored language from localStorage (SSR-safe)
 */
function getStoredLanguage(): Language {
  if (typeof window === "undefined") {
    return DEFAULT_LANGUAGE;
  }

  try {
    // Check new storage key first
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored && isValidLanguage(stored)) {
      return stored;
    }

    // Fall back to legacy key for backward compatibility
    const legacyStored = localStorage.getItem(LEGACY_STORAGE_KEY);
    if (legacyStored && isValidLanguage(legacyStored)) {
      // Migrate to new key
      localStorage.setItem(STORAGE_KEY, legacyStored);
      localStorage.removeItem(LEGACY_STORAGE_KEY);
      return legacyStored;
    }
  } catch (error) {
    console.warn("Failed to read language from localStorage:", error);
  }

  return DEFAULT_LANGUAGE;
}

/**
 * Save language to localStorage (SSR-safe)
 */
function saveLanguage(language: Language): void {
  if (typeof window === "undefined") {
    return;
  }

  try {
    localStorage.setItem(STORAGE_KEY, language);
    // Remove legacy key if it exists
    localStorage.removeItem(LEGACY_STORAGE_KEY);
  } catch (error) {
    console.warn("Failed to save language to localStorage:", error);
  }
}

interface LanguageProviderProps {
  children: React.ReactNode;
}

export function LanguageProvider({ children }: LanguageProviderProps) {
  // Start with default language on server, will hydrate on client
  const [language, setLanguageState] = useState<Language>(DEFAULT_LANGUAGE);
  const [isHydrated, setIsHydrated] = useState(false);

  // Hydrate language from localStorage on client mount
  useEffect(() => {
    const storedLanguage = getStoredLanguage();
    if (storedLanguage !== language) {
      setLanguageState(storedLanguage);
    }
    setIsHydrated(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Update document lang attribute when language changes
  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.lang = language;
    }
  }, [language]);

  const setLanguage = useCallback((newLanguage: Language) => {
    if (isValidLanguage(newLanguage)) {
      setLanguageState(newLanguage);
      saveLanguage(newLanguage);
    }
  }, []);

  const t = getTranslations(language);
  const locale = getLocale(language);

  // Formatting utilities bound to current language
  const formatDate = useCallback(
    (date: Date | string | number, options?: Intl.DateTimeFormatOptions) => {
      return formatDateUtil(date, language, options);
    },
    [language]
  );

  const formatNumber = useCallback(
    (value: number, options?: Intl.NumberFormatOptions) => {
      return formatNumberUtil(value, language, options);
    },
    [language]
  );

  const formatCurrency = useCallback(
    (value: number, currency: string = "INR") => {
      return formatCurrencyUtil(value, language, currency);
    },
    [language]
  );

  const formatRelativeTime = useCallback(
    (date: Date | string | number) => {
      return formatRelativeTimeUtil(date, language);
    },
    [language]
  );

  const value: LanguageContextValue = {
    language,
    setLanguage,
    t,
    locale,
    formatDate,
    formatNumber,
    formatCurrency,
    formatRelativeTime,
    isHydrated,
  };

  return (
    <LanguageContext.Provider value={value}>
      {children}
    </LanguageContext.Provider>
  );
}

/**
 * Hook to access language context
 */
export function useLanguage(): LanguageContextValue {
  const context = useContext(LanguageContext);
  if (!context) {
    throw new Error("useLanguage must be used within a LanguageProvider");
  }
  return context;
}

/**
 * Hook to access translations shorthand
 */
export function useTranslations(): TranslationKeys {
  const { t } = useLanguage();
  return t;
}
