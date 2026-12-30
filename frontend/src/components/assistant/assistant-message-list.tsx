"use client";

import React from "react";
import { useTranslations } from "@/i18n";
import { AssistantWelcome } from "./assistant-welcome";
import { AssistantSuggestions } from "./assistant-suggestions";

export interface AssistantMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
}

interface AssistantMessageListProps {
  messages: AssistantMessage[];
  onSelectSuggestion?: (question: string) => void;
}

export function AssistantMessageList({
  messages,
  onSelectSuggestion,
}: AssistantMessageListProps) {
  const t = useTranslations();

  if (messages.length === 0) {
    return (
      <div className="flex-1 overflow-y-auto bg-canvas p-4 space-y-4">
        <span className="sr-only">{t.assistant.emptyStateLabel}</span>
        <AssistantWelcome />
        <AssistantSuggestions onSelectSuggestion={onSelectSuggestion} />
      </div>
    );
  }

  return (
    <div
      className="flex-1 overflow-y-auto bg-canvas p-4 space-y-3"
      role="log"
      aria-live="polite"
    >
      {messages.map((msg) => (
        <div
          key={msg.id}
          className={
            msg.role === "user"
              ? "ml-auto max-w-[85%] rounded-sm border-2 border-ink bg-accent-gold/40 px-3 py-2 text-xs text-ink"
              : "mr-auto max-w-[85%] rounded-sm border border-rule-strong bg-surface px-3 py-2 text-xs text-ink"
          }
        >
          <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
        </div>
      ))}
    </div>
  );
}
