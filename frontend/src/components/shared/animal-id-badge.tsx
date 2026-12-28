"use client";

import * as React from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { useTranslations } from "@/i18n";

/**
 * Extract a concise, display-friendly identifier from a real backend tag or ID.
 * - Prefers trailing numeric groups (e.g. `MH-SAT-001` -> `001`) so badges match
 *   the three-digit convention in design_new.md without inventing IDs.
 * - Falls back to the short raw string when no numeric suffix is present.
 */
export function formatAnimalBadgeCode(raw: string | null | undefined): string {
  const value = (raw ?? "").trim();
  if (!value) return "—";
  const match = value.match(/(\d+)$/);
  if (match) {
    const digits = match[1];
    return digits.length < 3 ? digits.padStart(3, "0") : digits.slice(-4);
  }
  return value.length > 6 ? value.slice(0, 6).toUpperCase() : value.toUpperCase();
}

export interface AnimalIdBadgeProps {
  /** Real animal tag (e.g. `pashu_aadhaar_tag`) or UUID fallback. */
  code: string | null | undefined;
  /** Optional raw tooltip/title preserving the full backend identifier. */
  fullTag?: string | null;
  size?: "sm" | "md" | "lg";
  tone?: "gold" | "urgent" | "success" | "neutral";
  href?: string;
  className?: string;
}

const SIZE_CLASSES = {
  sm: "min-w-[42px] h-7 px-1.5 text-[13px]",
  md: "min-w-[52px] h-9 px-2 text-[17px]",
  lg: "min-w-[64px] h-11 px-2.5 text-[21px]",
};

const TONE_CLASSES = {
  gold: "bg-accent-gold text-ink border-ink",
  urgent: "bg-urgent text-surface border-ink",
  success: "bg-success text-success-ink border-ink",
  neutral: "bg-secondary text-ink border-ink",
};

export function AnimalIdBadge({
  code,
  fullTag,
  size = "md",
  tone = "gold",
  href,
  className,
}: AnimalIdBadgeProps) {
  const t = useTranslations();
  const display = formatAnimalBadgeCode(code);
  const title = fullTag ?? (code || undefined);

  const badge = (
    <span
      title={title}
      className={cn(
        "inline-flex items-center justify-center rounded-sm border-2 font-display font-extrabold tracking-tight tabular-nums leading-none shrink-0",
        SIZE_CLASSES[size],
        TONE_CLASSES[tone],
        href && "hover:brightness-95 transition-[filter]",
        className
      )}
    >
      {display}
    </span>
  );

  if (href) {
    return (
      <Link
        href={href}
        aria-label={
          title
            ? `${t.header.openAnimal} ${title}`
            : `${t.header.openAnimal} ${display}`
        }
        className="inline-flex rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:ring-offset-canvas"
      >
        {badge}
      </Link>
    );
  }

  return badge;
}
