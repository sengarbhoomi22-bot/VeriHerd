"use client";

import React, { useCallback, useEffect, useId, useRef, useState } from "react";
import { MessageSquare, X } from "lucide-react";
import { useAuth } from "@/contexts/auth-context";
import { useTranslations } from "@/i18n";
import { AssistantPanel } from "./assistant-panel";

export function AiAssistantWidget() {
  const t = useTranslations();
  const { selectedFarmMembership } = useAuth();
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const launcherRef = useRef<HTMLButtonElement | null>(null);

  const handleClose = useCallback(() => {
    setOpen(false);
    // Restore focus to the launcher button after closing.
    requestAnimationFrame(() => {
      launcherRef.current?.focus();
    });
  }, []);

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        handleClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, handleClose]);

  return (
    <div className="no-print">
      {open && (
        <AssistantPanel
          panelId={panelId}
          activeFarmName={selectedFarmMembership?.farm_name ?? null}
          onClose={handleClose}
        />
      )}

      <button
        ref={launcherRef}
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        aria-label={open ? t.assistant.launcherClose : t.assistant.launcherOpen}
        title={open ? t.assistant.launcherClose : t.assistant.launcherOpen}
        className="fixed bottom-5 right-5 z-40 inline-flex h-12 w-12 items-center justify-center rounded-full border-2 border-ink bg-header text-surface shadow-md transition-colors hover:bg-deep-green focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:ring-offset-canvas cursor-pointer"
      >
        {open ? (
          <X className="h-5 w-5 text-accent-gold" aria-hidden="true" />
        ) : (
          <MessageSquare className="h-5 w-5 text-accent-gold" aria-hidden="true" />
        )}
      </button>
    </div>
  );
}
