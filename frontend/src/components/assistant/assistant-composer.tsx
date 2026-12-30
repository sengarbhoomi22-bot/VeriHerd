"use client";

import React from "react";
import { Loader2, Mic, Send } from "lucide-react";
import { useTranslations } from "@/i18n";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";

interface AssistantComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  isSending: boolean;
}

export function AssistantComposer({
  value,
  onChange,
  onSend,
  isSending,
}: AssistantComposerProps) {
  const t = useTranslations();
  const canSend = value.trim().length > 0 && !isSending;

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (canSend) {
        onSend();
      }
    }
  };

  return (
    <div className="shrink-0 border-t-2 border-ink bg-surface px-3.5 py-3 space-y-2">
      <div className="flex items-end gap-2">
        <Textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={t.assistant.inputPlaceholder}
          aria-label={t.assistant.inputLabel}
          rows={2}
          disabled={isSending}
          className="min-h-[44px] max-h-28 resize-none text-xs leading-relaxed"
        />

        <div className="flex flex-col gap-1.5 shrink-0">
          <Tooltip delayDuration={150}>
            <TooltipTrigger asChild>
              <span className="inline-flex" tabIndex={0}>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled
                  aria-label={`${t.assistant.micLabel}: ${t.assistant.micDisabledReason}`}
                  title={t.assistant.micDisabledReason}
                  className="h-9 w-9 p-0 disabled:opacity-55"
                >
                  <Mic className="h-4 w-4" aria-hidden="true" />
                </Button>
              </span>
            </TooltipTrigger>
            <TooltipContent side="left">
              {t.assistant.micDisabledReason}
            </TooltipContent>
          </Tooltip>

          <Tooltip delayDuration={150}>
            <TooltipTrigger asChild>
              <span className="inline-flex">
                <Button
                  type="button"
                  size="sm"
                  variant="forest"
                  disabled={!canSend}
                  onClick={onSend}
                  aria-label={
                    isSending
                      ? t.assistant.sendingMessage
                      : canSend
                      ? t.assistant.sendLabel
                      : `${t.assistant.sendLabel}: ${t.assistant.sendDisabledReason}`
                  }
                  title={
                    isSending
                      ? t.assistant.sendingMessage
                      : canSend
                      ? t.assistant.sendLabel
                      : t.assistant.sendDisabledReason
                  }
                  className="h-9 w-9 p-0 disabled:opacity-55"
                >
                  {isSending ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <Send className="h-4 w-4" aria-hidden="true" />
                  )}
                </Button>
              </span>
            </TooltipTrigger>
            <TooltipContent side="left">
              {isSending
                ? t.assistant.sendingMessage
                : canSend
                ? t.assistant.sendLabel
                : t.assistant.sendDisabledReason}
            </TooltipContent>
          </Tooltip>
        </div>
      </div>

      <p className="text-[10px] leading-snug text-muted-foreground">
        {t.assistant.disclaimer}
      </p>
    </div>
  );
}
