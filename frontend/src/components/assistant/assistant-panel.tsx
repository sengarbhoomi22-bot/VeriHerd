"use client";

import React, { useState } from "react";
import { AssistantHeader } from "./assistant-header";
import {
  AssistantMessageList,
  type AssistantMessage,
} from "./assistant-message-list";
import { AssistantComposer } from "./assistant-composer";

interface AssistantPanelProps {
  panelId: string;
  activeFarmName?: string | null;
  onClose: () => void;
}

export function AssistantPanel({
  panelId,
  activeFarmName,
  onClose,
}: AssistantPanelProps) {
  const [draft, setDraft] = useState("");
  const messages: AssistantMessage[] = [];
  const titleId = `${panelId}-title`;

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
        onClose={onClose}
      />
      <AssistantMessageList
        messages={messages}
        onSelectSuggestion={(question) => setDraft(question)}
      />
      <AssistantComposer value={draft} onChange={setDraft} />
    </section>
  );
}
