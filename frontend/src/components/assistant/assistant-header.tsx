"use client";

import React from "react";
import { MessageSquare, X } from "lucide-react";
import { useTranslations } from "@/i18n";

interface AssistantHeaderProps {
  titleId: string;
  activeFarmName?: string | null;
  onClose: () => void;
}

export function AssistantHeader({
  titleId,
  activeFarmName,
  onClose,
}: AssistantHeaderProps) {
  const t = useTranslations();

  return (
    <div className="flex items-start justify-between gap-2 border-b-2 border-ink bg-header px-4 py-3 text-surface">
      <div className="flex items-start gap-2.5 min-w-0">
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-sm border-2 border-accent-gold bg-deep-green text-accent-gold">
          <MessageSquare className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <h2
            id={titleId}
            className="font-display text-base font-extrabold leading-tight tracking-tight text-surface truncate"
          >
            {t.assistant.title}
          </h2>
          {activeFarmName && (
            <p className="mt-0.5 inline-flex max-w-full items-center gap-1 rounded-sm border border-surface/40 bg-deep-green/80 px-1.5 py-0.5 text-[10px] font-semibold text-[#DCE8D2] truncate">
              <span className="sr-only">{t.assistant.activeFarmLabel}: </span>
              <span className="truncate">{activeFarmName}</span>
            </p>
          )}
        </div>
      </div>

      <button
        type="button"
        onClick={onClose}
        aria-label={t.assistant.close}
        className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-sm border-2 border-surface/60 bg-deep-green/70 text-surface transition-colors hover:bg-deep-green focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-gold cursor-pointer"
      >
        <X className="h-4 w-4" aria-hidden="true" />
      </button>
    </div>
  );
}
