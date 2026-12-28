"use client";

import React from "react";
import { Globe } from "lucide-react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useLanguage } from "@/contexts/language-context";
import { LANGUAGES } from "@/i18n";
import type { Language } from "@/i18n/types";

export interface LanguageSelectorProps {
  variant?: "topbar" | "surface";
}

export function LanguageSelector({ variant = "topbar" }: LanguageSelectorProps) {
  const { language, setLanguage, isHydrated, t } = useLanguage();

  // Show current language while hydrating to prevent flash
  const displayLanguage = isHydrated ? language : "en";

  const handleLanguageChange = (newLang: string) => {
    if (newLang === "en" || newLang === "hi" || newLang === "mr") {
      setLanguage(newLang as Language);
    }
  };

  const isSurface = variant === "surface";

  return (
    <div className="flex items-center gap-1.5">
      <Globe
        className={
          isSurface
            ? "h-4 w-4 text-forest shrink-0"
            : "h-4 w-4 text-[#DCE8D2] hidden sm:block shrink-0"
        }
        aria-hidden="true"
      />
      <Select value={displayLanguage} onValueChange={handleLanguageChange}>
        <SelectTrigger
          className={
            isSurface
              ? "h-9 w-[124px] sm:w-[136px] rounded-sm border border-border bg-white text-xs font-semibold text-charcoal hover:bg-warm/60 focus:ring-forest focus:border-forest [&>svg]:text-charcoal/80"
              : "h-10 w-[100px] sm:w-[130px] rounded-sm border-2 border-surface/65 bg-deep-green text-xs font-semibold text-surface hover:bg-[#1E3D2A] focus:ring-accent-gold focus:border-accent-gold [&>svg]:text-surface [&>svg]:opacity-90"
          }
          aria-label={t.header.selectLanguage}
        >
          <SelectValue>
            {LANGUAGES.find((l) => l.code === displayLanguage)?.nativeLabel}
          </SelectValue>
        </SelectTrigger>
        <SelectContent>
          {LANGUAGES.map((lang) => (
            <SelectItem key={lang.code} value={lang.code}>
              <span className="flex items-center gap-2">
                <span className="font-semibold">{lang.nativeLabel}</span>
                {lang.code !== lang.label.toLowerCase() && (
                  <span className="text-muted-foreground text-[11px]">
                    ({lang.label})
                  </span>
                )}
              </span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
