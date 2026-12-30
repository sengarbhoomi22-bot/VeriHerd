"use client";

import React from "react";
import { Loader2, Mic, Send, Square, X } from "lucide-react";
import { useTranslations } from "@/i18n";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import type { VoiceErrorKind, VoiceRecorderStatus } from "./use-audio-recorder";

interface AssistantComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  isSending: boolean;
  voiceStatus: VoiceRecorderStatus;
  voiceElapsedSeconds: number;
  voiceErrorKind: VoiceErrorKind | null;
  voiceNotice: string | null;
  onStartVoice: () => void;
  onStopVoice: () => void;
  onCancelVoice: () => void;
}

function formatTimer(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function AssistantComposer({
  value,
  onChange,
  onSend,
  isSending,
  voiceStatus,
  voiceElapsedSeconds,
  voiceErrorKind,
  voiceNotice,
  onStartVoice,
  onStopVoice,
  onCancelVoice,
}: AssistantComposerProps) {
  const t = useTranslations();
  const isBusyVoice =
    voiceStatus === "requesting_permission" ||
    voiceStatus === "recording" ||
    voiceStatus === "uploading";
  const canSend = value.trim().length > 0 && !isSending && !isBusyVoice;

  const voiceErrorMessage =
    voiceErrorKind === null
      ? null
      : voiceErrorKind === "unsupported"
      ? t.assistant.voiceUnsupportedBrowser
      : voiceErrorKind === "permission_denied"
      ? t.assistant.voicePermissionDenied
      : voiceErrorKind === "unavailable"
      ? t.assistant.voiceUnavailable
      : voiceErrorKind === "too_long"
      ? t.assistant.voiceTooLong
      : voiceErrorKind === "too_large"
      ? t.assistant.voiceTooLarge
      : voiceErrorKind === "unsupported_format"
      ? t.assistant.voiceUnsupportedFormat
      : voiceErrorKind === "no_speech"
      ? t.assistant.voiceNoSpeech
      : voiceErrorKind === "rate_limited"
      ? t.assistant.rateLimited
      : voiceErrorKind === "service_unavailable"
      ? t.assistant.serviceUnavailable
      : voiceErrorKind === "timeout"
      ? t.assistant.timeoutError
      : voiceErrorKind === "cancelled"
      ? t.assistant.voiceCancelled
      : t.assistant.voiceFailed;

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
      {voiceStatus === "requesting_permission" && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-sm border border-rule-strong bg-canvas px-2.5 py-1.5 text-[11px] font-medium text-ink"
        >
          <Loader2 className="h-3.5 w-3.5 animate-spin text-header" aria-hidden="true" />
          <span>{t.assistant.voiceRequestingPermission}</span>
        </div>
      )}

      {voiceStatus === "recording" && (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center justify-between gap-2 rounded-sm border border-urgent bg-red-soft/80 px-2.5 py-1.5 text-[11px] font-semibold text-[#6D1E14]"
        >
          <span className="inline-flex items-center gap-2 tabular-nums">
            <span className="h-2 w-2 rounded-full bg-urgent animate-pulse" aria-hidden="true" />
            <span>
              {t.assistant.voiceRecording} · {formatTimer(voiceElapsedSeconds)} / 1:00
            </span>
          </span>
          <span className="inline-flex items-center gap-1">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={onCancelVoice}
              aria-label={t.assistant.voiceCancel}
              className="h-7 gap-1 px-2 text-[11px]"
            >
              <X className="h-3 w-3" aria-hidden="true" />
              {t.common.cancel}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="forest"
              onClick={onStopVoice}
              aria-label={t.assistant.voiceStop}
              className="h-7 gap-1 px-2 text-[11px]"
            >
              <Square className="h-3 w-3" aria-hidden="true" />
              {t.assistant.voiceStop}
            </Button>
          </span>
        </div>
      )}

      {voiceStatus === "uploading" && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-sm border border-rule-strong bg-canvas px-2.5 py-1.5 text-[11px] font-medium text-ink"
        >
          <Loader2 className="h-3.5 w-3.5 animate-spin text-header" aria-hidden="true" />
          <span>{t.assistant.voiceUploading}</span>
        </div>
      )}

      {voiceNotice && !isBusyVoice && (
        <p role="status" className="text-[11px] font-medium text-header">
          {voiceNotice}
        </p>
      )}

      {voiceErrorMessage && !isBusyVoice && (
        <p
          role={voiceErrorKind === "cancelled" ? "status" : "alert"}
          className={
            voiceErrorKind === "cancelled"
              ? "text-[11px] font-medium text-muted-foreground"
              : "text-[11px] font-medium text-urgent"
          }
        >
          {voiceErrorMessage}
        </p>
      )}

      <div className="flex items-end gap-2">
        <Textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={t.assistant.inputPlaceholder}
          aria-label={t.assistant.inputLabel}
          rows={2}
          disabled={isSending || voiceStatus === "uploading"}
          className="min-h-[44px] max-h-28 resize-none text-xs leading-relaxed"
        />

        <div className="flex flex-col gap-1.5 shrink-0">
          <Tooltip delayDuration={150}>
            <TooltipTrigger asChild>
              <span className="inline-flex">
                <Button
                  type="button"
                  size="sm"
                  variant={voiceStatus === "recording" ? "destructive" : "outline"}
                  disabled={
                    isSending ||
                    voiceStatus === "requesting_permission" ||
                    voiceStatus === "uploading"
                  }
                  onClick={
                    voiceStatus === "recording" ? onStopVoice : onStartVoice
                  }
                  aria-label={
                    voiceStatus === "recording"
                      ? t.assistant.voiceStop
                      : t.assistant.voiceStart
                  }
                  title={
                    voiceStatus === "recording"
                      ? t.assistant.voiceStop
                      : t.assistant.voiceStart
                  }
                  className="h-9 w-9 p-0 disabled:opacity-55"
                >
                  {voiceStatus === "recording" ? (
                    <Square className="h-4 w-4" aria-hidden="true" />
                  ) : voiceStatus === "uploading" ||
                    voiceStatus === "requesting_permission" ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <Mic className="h-4 w-4" aria-hidden="true" />
                  )}
                </Button>
              </span>
            </TooltipTrigger>
            <TooltipContent side="left">
              {voiceStatus === "recording"
                ? t.assistant.voiceStop
                : t.assistant.voiceStart}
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
