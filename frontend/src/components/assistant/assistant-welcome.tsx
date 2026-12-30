"use client";

import React from "react";
import { CheckCircle2, Info } from "lucide-react";
import { useTranslations } from "@/i18n";

export function AssistantWelcome() {
  const t = useTranslations();

  const capabilities = [
    t.assistant.capWorkflows,
    t.assistant.capFarmManagement,
    t.assistant.capLivestockHealth,
    t.assistant.capGeneralFarming,
  ];

  return (
    <div className="space-y-3">
      <div className="rounded-sm border-2 border-rule-strong bg-surface p-3.5 space-y-2">
        <h3 className="font-display text-sm font-extrabold text-ink">
          {t.assistant.welcomeTitle}
        </h3>
        <p className="text-xs text-muted-foreground leading-relaxed">
          {t.assistant.welcomeDescription}
        </p>
        <ul className="space-y-1.5 pt-1 text-xs text-ink">
          {capabilities.map((item) => (
            <li key={item} className="flex items-start gap-2">
              <CheckCircle2
                className="mt-0.5 h-3.5 w-3.5 shrink-0 text-header"
                aria-hidden="true"
              />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </div>

      <div
        role="note"
        className="flex items-start gap-2 rounded-sm border border-amber-muted/50 bg-mustard-soft/70 px-3 py-2 text-[11px] font-medium text-ink leading-relaxed"
      >
        <Info
          className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink/80"
          aria-hidden="true"
        />
        <span>{t.assistant.notConnectedNotice}</span>
      </div>
    </div>
  );
}
