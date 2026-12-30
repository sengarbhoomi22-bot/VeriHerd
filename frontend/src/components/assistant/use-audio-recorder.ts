"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type { AssistantLanguage } from "@/types/api";

export type VoiceRecorderStatus =
  | "idle"
  | "requesting_permission"
  | "recording"
  | "uploading"
  | "error";

export type VoiceErrorKind =
  | "unsupported"
  | "permission_denied"
  | "unavailable"
  | "too_long"
  | "too_large"
  | "unsupported_format"
  | "no_speech"
  | "rate_limited"
  | "service_unavailable"
  | "timeout"
  | "failed"
  | "cancelled";

export const MAX_RECORDING_SECONDS = 60;
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const PREFERRED_MIME_TYPES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/ogg;codecs=opus",
  "audio/mp4",
  "audio/wav",
];

function pickSupportedMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  if (typeof MediaRecorder.isTypeSupported !== "function") return undefined;
  return PREFERRED_MIME_TYPES.find((mime) => MediaRecorder.isTypeSupported(mime));
}

export function useAudioRecorder(opts: {
  language: AssistantLanguage;
  onTranscript: (transcript: string) => void;
}) {
  const { language, onTranscript } = opts;
  const [status, setStatus] = useState<VoiceRecorderStatus>("idle");
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [errorKind, setErrorKind] = useState<VoiceErrorKind | null>(null);

  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const startedAtRef = useRef<number>(0);
  const cancelledRef = useRef(false);
  const abortRef = useRef<AbortController | null>(null);
  const mountedRef = useRef(true);

  const stopTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const releaseTracks = useCallback(() => {
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
  }, []);

  const clearRecordingState = useCallback(() => {
    stopTimer();
    releaseTracks();
    recorderRef.current = null;
    chunksRef.current = [];
  }, [releaseTracks, stopTimer]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cancelledRef.current = true;
      abortRef.current?.abort();
      if (recorderRef.current && recorderRef.current.state !== "inactive") {
        try {
          recorderRef.current.stop();
        } catch {
          // Ignore stop errors during unmount cleanup.
        }
      }
      clearRecordingState();
    };
  }, [clearRecordingState]);

  const uploadBlob = useCallback(
    async (blob: Blob, durationSeconds: number) => {
      if (!mountedRef.current) return;
      if (blob.size === 0) {
        setErrorKind("no_speech");
        setStatus("error");
        return;
      }
      if (blob.size > MAX_UPLOAD_BYTES) {
        setErrorKind("too_large");
        setStatus("error");
        return;
      }

      setStatus("uploading");
      setErrorKind(null);
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      try {
        const res = await vatasaraApi.assistant.transcribe(
          { audio: blob, language, durationSeconds },
          controller.signal
        );
        if (!mountedRef.current || controller.signal.aborted) return;
        onTranscript(res.transcript);
        setStatus("idle");
        setElapsedSeconds(0);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (!mountedRef.current) return;
        if (err instanceof ApiError) {
          if (err.status === 413) setErrorKind("too_large");
          else if (err.status === 415) setErrorKind("unsupported_format");
          else if (err.status === 422) setErrorKind("no_speech");
          else if (err.status === 429) setErrorKind("rate_limited");
          else if (err.status === 503) setErrorKind("service_unavailable");
          else if (err.status === 504) setErrorKind("timeout");
          else setErrorKind("failed");
        } else {
          setErrorKind("failed");
        }
        setStatus("error");
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
      }
    },
    [language, onTranscript]
  );

  const stopRecording = useCallback(() => {
    const recorder = recorderRef.current;
    if (!recorder || recorder.state === "inactive") return;
    stopTimer();
    try {
      recorder.stop();
    } catch {
      clearRecordingState();
      if (mountedRef.current) {
        setErrorKind("failed");
        setStatus("error");
      }
    }
  }, [clearRecordingState, stopTimer]);

  const cancelRecording = useCallback(() => {
    cancelledRef.current = true;
    abortRef.current?.abort();
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      try {
        recorder.stop();
      } catch {
        // Ignore stop errors while cancelling.
      }
    }
    clearRecordingState();
    if (mountedRef.current) {
      setElapsedSeconds(0);
      setErrorKind("cancelled");
      setStatus("idle");
    }
  }, [clearRecordingState]);

  const startRecording = useCallback(async () => {
    if (status === "requesting_permission" || status === "recording" || status === "uploading") {
      return;
    }

    if (
      typeof window === "undefined" ||
      typeof MediaRecorder === "undefined" ||
      !navigator.mediaDevices?.getUserMedia
    ) {
      setErrorKind("unsupported");
      setStatus("error");
      return;
    }

    setErrorKind(null);
    setElapsedSeconds(0);
    setStatus("requesting_permission");
    cancelledRef.current = false;

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      if (!mountedRef.current) return;
      const name = err instanceof DOMException ? err.name : "";
      if (name === "NotAllowedError" || name === "PermissionDeniedError") {
        setErrorKind("permission_denied");
      } else {
        setErrorKind("unavailable");
      }
      setStatus("error");
      return;
    }

    if (!mountedRef.current || cancelledRef.current) {
      for (const track of stream.getTracks()) track.stop();
      return;
    }

    streamRef.current = stream;
    chunksRef.current = [];
    const mimeType = pickSupportedMimeType();
    let recorder: MediaRecorder;
    try {
      recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);
    } catch {
      clearRecordingState();
      setErrorKind("unsupported_format");
      setStatus("error");
      return;
    }

    recorderRef.current = recorder;
    startedAtRef.current = Date.now();

    recorder.ondataavailable = (event: BlobEvent) => {
      if (event.data && event.data.size > 0) {
        chunksRef.current.push(event.data);
      }
    };

    recorder.onstop = () => {
      const wasCancelled = cancelledRef.current;
      const durationSec = Math.max(0, (Date.now() - startedAtRef.current) / 1000);
      const effectiveMime = recorder.mimeType || mimeType || "audio/webm";
      const blob = new Blob(chunksRef.current, { type: effectiveMime });
      clearRecordingState();
      if (!wasCancelled) {
        void uploadBlob(blob, durationSec);
      }
    };

    recorder.onerror = () => {
      clearRecordingState();
      if (mountedRef.current) {
        setErrorKind("failed");
        setStatus("error");
      }
    };

    recorder.start();
    setStatus("recording");

    timerRef.current = window.setInterval(() => {
      const secs = Math.floor((Date.now() - startedAtRef.current) / 1000);
      if (!mountedRef.current) return;
      if (secs >= MAX_RECORDING_SECONDS) {
        setElapsedSeconds(MAX_RECORDING_SECONDS);
        stopRecording();
      } else {
        setElapsedSeconds(secs);
      }
    }, 250);
  }, [clearRecordingState, status, stopRecording, uploadBlob]);

  const clearError = useCallback(() => {
    setErrorKind(null);
    if (status === "error") setStatus("idle");
  }, [status]);

  return {
    status,
    elapsedSeconds,
    errorKind,
    startRecording,
    stopRecording,
    cancelRecording,
    clearError,
  };
}
