"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type { AssistantLanguage } from "@/types/api";

export type SpeechPlaybackStatus =
  | "idle"
  | "generating"
  | "playing"
  | "paused"
  | "error";

export type SpeechPlaybackErrorKind =
  | "unavailable"
  | "rateLimited"
  | "timeout"
  | "failed";

export interface UseSpeechPlaybackResult {
  activeMessageId: string | null;
  status: SpeechPlaybackStatus;
  errorKind: SpeechPlaybackErrorKind | null;
  errorMessageId: string | null;
  play: (messageId: string, text: string, language: AssistantLanguage) => Promise<void>;
  pause: () => void;
  resume: () => Promise<void>;
  stop: () => void;
}

export function useSpeechPlayback(): UseSpeechPlaybackResult {
  const [activeMessageId, setActiveMessageId] = useState<string | null>(null);
  const [status, setStatus] = useState<SpeechPlaybackStatus>("idle");
  const [errorKind, setErrorKind] = useState<SpeechPlaybackErrorKind | null>(null);
  const [errorMessageId, setErrorMessageId] = useState<string | null>(null);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const blobUrlCacheRef = useRef<Map<string, string>>(new Map());
  const mountedRef = useRef(true);

  const releaseAudioElement = useCallback(() => {
    const audio = audioRef.current;
    if (audio) {
      audio.onended = null;
      audio.onerror = null;
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
      audioRef.current = null;
    }
  }, []);

  const stop = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    releaseAudioElement();
    if (mountedRef.current) {
      setActiveMessageId(null);
      setStatus("idle");
      setErrorKind(null);
      setErrorMessageId(null);
    }
  }, [releaseAudioElement]);

  useEffect(() => {
    mountedRef.current = true;
    const cache = blobUrlCacheRef.current;
    return () => {
      mountedRef.current = false;
      abortRef.current?.abort();
      abortRef.current = null;
      releaseAudioElement();
      cache.forEach((url) => URL.revokeObjectURL(url));
      cache.clear();
    };
  }, [releaseAudioElement]);

  const startElementPlayback = useCallback(
    async (messageId: string, url: string) => {
      releaseAudioElement();
      const audio = new Audio(url);
      audioRef.current = audio;

      audio.onended = () => {
        if (audioRef.current === audio) {
          releaseAudioElement();
          if (mountedRef.current) {
            setActiveMessageId(null);
            setStatus("idle");
          }
        }
      };

      audio.onerror = () => {
        if (audioRef.current === audio) {
          releaseAudioElement();
          if (mountedRef.current) {
            setActiveMessageId(null);
            setStatus("error");
            setErrorKind("failed");
            setErrorMessageId(messageId);
          }
        }
      };

      await audio.play();
      if (mountedRef.current && audioRef.current === audio) {
        setActiveMessageId(messageId);
        setStatus("playing");
        setErrorKind(null);
        setErrorMessageId(null);
      }
    },
    [releaseAudioElement]
  );

  const play = useCallback(
    async (messageId: string, text: string, language: AssistantLanguage) => {
      const cleaned = text.trim();
      if (!cleaned) return;

      // Cancel any in-flight request or currently playing audio (single active stream).
      abortRef.current?.abort();
      abortRef.current = null;
      releaseAudioElement();

      setErrorKind(null);
      setErrorMessageId(null);

      const cacheKey = `${messageId}:${language}`;
      const cachedUrl = blobUrlCacheRef.current.get(cacheKey);
      if (cachedUrl) {
        try {
          await startElementPlayback(messageId, cachedUrl);
          return;
        } catch {
          URL.revokeObjectURL(cachedUrl);
          blobUrlCacheRef.current.delete(cacheKey);
        }
      }

      setActiveMessageId(messageId);
      setStatus("generating");

      const controller = new AbortController();
      abortRef.current = controller;

      try {
        const blob = await vatasaraApi.assistant.speak(
          { text: cleaned, language },
          controller.signal
        );
        if (controller.signal.aborted || !mountedRef.current) return;

        if (!blob || blob.size === 0) {
          setActiveMessageId(null);
          setStatus("error");
          setErrorKind("failed");
          setErrorMessageId(messageId);
          return;
        }

        const url = URL.createObjectURL(blob);
        blobUrlCacheRef.current.set(cacheKey, url);
        await startElementPlayback(messageId, url);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (!mountedRef.current) return;

        setActiveMessageId(null);
        setStatus("error");
        setErrorMessageId(messageId);
        if (err instanceof ApiError) {
          if (err.status === 503) setErrorKind("unavailable");
          else if (err.status === 429) setErrorKind("rateLimited");
          else if (err.status === 504) setErrorKind("timeout");
          else setErrorKind("failed");
        } else {
          setErrorKind("failed");
        }
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
      }
    },
    [releaseAudioElement, startElementPlayback]
  );

  const pause = useCallback(() => {
    const audio = audioRef.current;
    if (audio && !audio.paused) {
      audio.pause();
      if (mountedRef.current) {
        setStatus("paused");
      }
    }
  }, []);

  const resume = useCallback(async () => {
    const audio = audioRef.current;
    if (audio && audio.paused) {
      try {
        await audio.play();
        if (mountedRef.current) {
          setStatus("playing");
        }
      } catch {
        const currentId = activeMessageId;
        releaseAudioElement();
        if (mountedRef.current) {
          setActiveMessageId(null);
          setStatus("error");
          setErrorKind("failed");
          setErrorMessageId(currentId);
        }
      }
    }
  }, [activeMessageId, releaseAudioElement]);

  return {
    activeMessageId,
    status,
    errorKind,
    errorMessageId,
    play,
    pause,
    resume,
    stop,
  };
}
