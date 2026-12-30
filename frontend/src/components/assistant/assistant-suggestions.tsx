"use client";

import React from "react";
import { useTranslations } from "@/i18n";

interface AssistantSuggestionsProps {
  onSelectSuggestion?: (question: string) => void;
}

export function AssistantSuggestions({
  onSelectSuggestion,
}: AssistantSuggestionsProps) {
  const t = useTranslations();

  const suggestions = [
    t.assistant.suggestionUseVeriHerd,
    t.assistant.suggestionManageAnimals,
    t.assistant.suggestionTrackHealth,
    t.assistant.suggestionAssistantHelp,
  ];

  return (
    <div className="space-y-2">
      <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
        {t.assistant.suggestionsTitle}
      </p>
      <div className="flex flex-wrap gap-1.5">
        {suggestions.map((question) => (
          <button
            key={question}
            type="button"
            onClick={() => onSelectSuggestion?.(question)}
            className="rounded-sm border border-rule-strong bg-surface px-2.5 py-1.5 text-left text-[11px] font-semibold text-ink transition-colors hover:border-ink hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink cursor-pointer"
          >
            {question}
          </button>
        ))}
      </div>
    </div>
  );
}
