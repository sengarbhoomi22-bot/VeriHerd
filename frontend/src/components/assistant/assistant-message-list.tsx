"use client";

import React, { useEffect, useRef } from "react";
import { AlertCircle, Loader2, RefreshCw } from "lucide-react";
import { useTranslations } from "@/i18n";
import { Button } from "@/components/ui/button";
import { AssistantWelcome } from "./assistant-welcome";
import { AssistantSuggestions } from "./assistant-suggestions";

export interface AssistantMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  citations?: string[];
}

interface AssistantMessageListProps {
  messages: AssistantMessage[];
  isSending: boolean;
  errorMessage: string | null;
  onRetry?: () => void;
  onSelectSuggestion?: (question: string) => void;
}

export function AssistantMessageList({
  messages,
  isSending,
  errorMessage,
  onRetry,
  onSelectSuggestion,
}: AssistantMessageListProps) {
  const t = useTranslations();
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, isSending, errorMessage]);

  if (messages.length === 0 && !isSending && !errorMessage) {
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
          {msg.role === "assistant" && msg.citations && msg.citations.length > 0 && (
            <p className="mt-1.5 border-t border-rule pt-1 text-[10px] text-muted-foreground font-mono truncate">
              {t.assistant.sourcesLabel}: {msg.citations.slice(0, 3).map((id) => id.slice(0, 8)).join(", ")}
            </p>
          )}
        </div>
      ))}

      {isSending && (
        <div
          role="status"
          className="mr-auto inline-flex items-center gap-2 rounded-sm border border-rule-strong bg-surface px-3 py-2 text-xs text-muted-foreground"
        >
          <Loader2 className="h-3.5 w-3.5 animate-spin text-header" aria-hidden="true" />
          <span>{t.assistant.thinking}</span>
        </div>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="rounded-sm border border-urgent/60 bg-red-soft/70 px-3 py-2 text-xs text-[#6D1E14] space-y-2"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-urgent" aria-hidden="true" />
            <span className="leading-relaxed">{errorMessage}</span>
          </div>
          {onRetry && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={onRetry}
              disabled={isSending}
              className="h-7 gap-1.5 text-[11px]"
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              {t.assistant.retry}
            </Button>
          )}
        </div>
      )}

      <div ref={bottomRef} />
    </div>
  );
}
