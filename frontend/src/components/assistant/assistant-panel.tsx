"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/contexts/auth-context";
import { useLanguage, useTranslations } from "@/i18n";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type { AssistantHistoryMessage } from "@/types/api";
import { AssistantHeader } from "./assistant-header";
import {
  AssistantMessageList,
  type AssistantMessage,
} from "./assistant-message-list";
import { AssistantComposer } from "./assistant-composer";
import { useAudioRecorder } from "./use-audio-recorder";
import { useSpeechPlayback } from "./use-speech-playback";

const MAX_HISTORY_MESSAGES = 20;

interface AssistantPanelProps {
  panelId: string;
  activeFarmName?: string | null;
  onClose: () => void;
}

type ErrorKind =
  | "empty"
  | "unavailable"
  | "rateLimited"
  | "timeout"
  | "connection"
  | "response";

function makeMessageId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `msg-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
}

export function AssistantPanel({
  panelId,
  activeFarmName,
  onClose,
}: AssistantPanelProps) {
  const t = useTranslations();
  const { language } = useLanguage();
  const { selectedFarmId } = useAuth();
  const [draft, setDraft] = useState("");
  const [messages, setMessages] = useState<AssistantMessage[]>([]);
  const [isSending, setIsSending] = useState(false);
  const [errorKind, setErrorKind] = useState<ErrorKind | null>(null);
  const [failedPrompt, setFailedPrompt] = useState<string | null>(null);
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const titleId = `${panelId}-title`;

  const handleTranscript = useCallback((transcript: string) => {
    setDraft((prev) => (prev.trim() ? `${prev.trim()} ${transcript}` : transcript));
    setVoiceNotice(t.assistant.voiceTranscriptReady);
  }, [t.assistant.voiceTranscriptReady]);

  const recorder = useAudioRecorder({
    language,
    onTranscript: handleTranscript,
  });

  const speech = useSpeechPlayback();

  const handleClose = useCallback(() => {
    speech.stop();
    onClose();
  }, [onClose, speech]);

  const handleSpeakMessage = useCallback(
    (msg: AssistantMessage) => {
      void speech.play(msg.id, msg.content, msg.language ?? language);
    },
    [language, speech]
  );

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const errorMessage =
    errorKind === null
      ? null
      : errorKind === "empty"
      ? t.assistant.emptyMessageError
      : errorKind === "unavailable"
      ? t.assistant.serviceUnavailable
      : errorKind === "rateLimited"
      ? t.assistant.rateLimited
      : errorKind === "timeout"
      ? t.assistant.timeoutError
      : errorKind === "connection"
      ? t.assistant.connectionError
      : t.assistant.responseError;

  const sendPrompt = useCallback(
    async (rawText: string, options?: { isRetry?: boolean }) => {
      const text = rawText.trim();
      if (!text) {
        setErrorKind("empty");
        return;
      }
      if (isSending) return;

      const history: AssistantHistoryMessage[] = messages
        .slice(-MAX_HISTORY_MESSAGES)
        .map((m) => ({ role: m.role, content: m.content }));

      setErrorKind(null);
      setFailedPrompt(null);
      setVoiceNotice(null);
      setIsSending(true);

      if (!options?.isRetry) {
        const userMessage: AssistantMessage = {
          id: makeMessageId(),
          role: "user",
          content: text,
          createdAt: new Date().toISOString(),
        };
        setMessages((prev) => [...prev.slice(-(MAX_HISTORY_MESSAGES - 1)), userMessage]);
        setDraft("");
      }

      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      try {
        const res = await vatasaraApi.assistant.chat(
          {
            message: text,
            language,
            farm_id: selectedFarmId ?? undefined,
            history: options?.isRetry
              ? messages
                  .slice(0, -1)
                  .slice(-MAX_HISTORY_MESSAGES)
                  .map((m) => ({ role: m.role, content: m.content }))
              : history,
          },
          controller.signal
        );

        if (controller.signal.aborted) return;

        const assistantMessage: AssistantMessage = {
          id: makeMessageId(),
          role: "assistant",
          content: res.reply,
          createdAt: new Date().toISOString(),
          language: res.language,
          citations: res.context_used ? res.citations : undefined,
        };
        setMessages((prev) => [...prev.slice(-(MAX_HISTORY_MESSAGES - 1)), assistantMessage]);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setFailedPrompt(text);
        if (err instanceof ApiError) {
          if (err.status === 503) setErrorKind("unavailable");
          else if (err.status === 429) setErrorKind("rateLimited");
          else if (err.status === 504) setErrorKind("timeout");
          else if (err.status === 0) setErrorKind("connection");
          else setErrorKind("response");
        } else {
          setErrorKind("connection");
        }
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
        setIsSending(false);
      }
    },
    [isSending, language, messages, selectedFarmId]
  );

  const handleSend = useCallback(() => {
    void sendPrompt(draft);
  }, [draft, sendPrompt]);

  const handleRetry = useCallback(() => {
    if (!failedPrompt) return;
    void sendPrompt(failedPrompt, { isRetry: true });
  }, [failedPrompt, sendPrompt]);

  return (
    <section
      id={panelId}
      role="dialog"
      aria-modal="false"
      aria-labelledby={titleId}
      className="fixed inset-x-3 bottom-20 z-40 flex max-h-[82vh] flex-col overflow-hidden rounded-md border-2 border-ink bg-canvas shadow-lg sm:inset-x-auto sm:right-5 sm:bottom-20 sm:w-[400px] sm:max-h-[600px] no-print"
    >
      <AssistantHeader
        titleId={titleId}
        activeFarmName={activeFarmName}
        onClose={handleClose}
      />
      <AssistantMessageList
        messages={messages}
        isSending={isSending}
        errorMessage={errorMessage}
        onRetry={failedPrompt ? handleRetry : undefined}
        onSelectSuggestion={(question) => setDraft(question)}
        playbackMessageId={speech.activeMessageId}
        playbackStatus={speech.status}
        playbackErrorKind={speech.errorKind}
        playbackErrorMessageId={speech.errorMessageId}
        onSpeak={handleSpeakMessage}
        onPauseSpeech={speech.pause}
        onResumeSpeech={() => void speech.resume()}
        onStopSpeech={speech.stop}
      />
      <AssistantComposer
        value={draft}
        onChange={(next) => {
          setDraft(next);
          if (voiceNotice) setVoiceNotice(null);
          if (recorder.errorKind) recorder.clearError();
        }}
        onSend={handleSend}
        isSending={isSending}
        voiceStatus={recorder.status}
        voiceElapsedSeconds={recorder.elapsedSeconds}
        voiceErrorKind={recorder.errorKind}
        voiceNotice={voiceNotice}
        onStartVoice={() => {
          setVoiceNotice(null);
          void recorder.startRecording();
        }}
        onStopVoice={recorder.stopRecording}
        onCancelVoice={recorder.cancelRecording}
      />
    </section>
  );
}
