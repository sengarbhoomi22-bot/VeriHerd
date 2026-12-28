"use client";

import React from "react";
import Link from "next/link";
import { AlertCircle, Check, Clock, Minus } from "lucide-react";
import { cn } from "@/lib/utils";
import { useTranslations } from "@/i18n";
import { formatAnimalBadgeCode } from "@/components/shared/animal-id-badge";
import type { HerdCellState, HerdGridEntry } from "@/lib/today-tasks";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface HerdStatusGridProps {
  entries: HerdGridEntry[];
  totalCount: number;
  error?: string | null;
}

const CELL_STYLES: Record<HerdCellState, string> = {
  act_now: "border-ink bg-urgent text-surface hover:bg-[#8E3224]",
  due: "border-ink bg-accent-gold text-ink hover:bg-[#E0A714]",
  fine: "border-[#7F9B74] bg-success text-success-ink hover:bg-[#CBE0BC]",
  inactive: "border-rule-strong bg-secondary text-muted-foreground hover:bg-[#E6DCCB]",
};

function StateSymbol({ state }: { state: HerdCellState }) {
  if (state === "act_now") return <AlertCircle className="h-3 w-3 shrink-0" aria-hidden="true" />;
  if (state === "due") return <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />;
  if (state === "fine") return <Check className="h-3 w-3 shrink-0" aria-hidden="true" />;
  return <Minus className="h-3 w-3 shrink-0" aria-hidden="true" />;
}

export function HerdStatusGrid({ entries, totalCount, error }: HerdStatusGridProps) {
  const t = useTranslations();
  
  const STATE_LABELS: Record<HerdCellState, string> = {
    act_now: t.dashboard.actNow,
    due: t.dashboard.taskDue,
    fine: t.dashboard.fine,
    inactive: t.dashboard.inactiveFarm,
  };
  const counts = entries.reduce<Record<HerdCellState, number>>(
    (acc, e) => {
      acc[e.state] += 1;
      return acc;
    },
    { act_now: 0, due: 0, fine: 0, inactive: 0 }
  );

  return (
    <Card emphasis="strong" className="bg-surface">
      <CardHeader className="pb-3 border-b border-rule">
        <div className="flex items-baseline justify-between gap-2">
          <CardTitle className="font-display text-xl font-extrabold text-ink">
            {error ? t.dashboard.theHerd : `${t.dashboard.theHerdAll} ${totalCount}`}
          </CardTitle>
          <Link
            href="/animals"
            className="text-xs font-semibold text-header underline underline-offset-4 hover:text-ink"
          >
            {t.dashboard.fullList}
          </Link>
        </div>
        {!error && totalCount > entries.length && (
          <p className="text-[11px] font-medium text-muted-foreground">
            {t.dashboard.showingFirst} {entries.length} {t.dashboard.ofTotal} {totalCount} {t.dashboard.registeredAnimals}
          </p>
        )}
      </CardHeader>

      <CardContent className="pt-4 space-y-4">
        {error ? (
          <p className="text-xs font-medium text-urgent">{error}</p>
        ) : entries.length === 0 ? (
          <div className="rounded-sm border border-dashed border-rule-strong bg-canvas px-4 py-6 text-center text-xs text-muted-foreground">
            {t.dashboard.noAnimalsRegistered}{" "}
            <Link href="/animals" className="font-semibold text-header underline">
              {t.dashboard.addAnimals}
            </Link>
          </div>
        ) : (
          <>
            <div
              className="grid grid-cols-4 sm:grid-cols-6 lg:grid-cols-4 gap-2"
              role="list"
              aria-label={t.dashboard.herdStatusGrid}
            >
              {entries.map((entry) => {
                const { animal, state, reason } = entry;
                const code = formatAnimalBadgeCode(
                  animal.pashu_aadhaar_tag ?? animal.id
                );
                const displayName =
                  animal.display_name?.trim() ||
                  animal.pashu_aadhaar_tag ||
                  animal.id.slice(0, 8);
                return (
                  <div key={animal.id} role="listitem">
                    <Link
                      href={`/animals/${animal.id}`}
                      title={`${displayName} (${animal.pashu_aadhaar_tag ?? animal.id.slice(0, 8)}) — ${STATE_LABELS[state]}: ${reason}`}
                      aria-label={`${displayName}, ${t.dashboard.tag} ${code}, ${STATE_LABELS[state]}: ${reason}`}
                      className={cn(
                        "flex min-h-[44px] flex-col items-center justify-center rounded-sm border-2 px-1 py-1.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:ring-offset-surface",
                        CELL_STYLES[state]
                      )}
                    >
                      <span className="font-display text-[15px] font-extrabold leading-none tabular-nums">
                        {code}
                      </span>
                      <span className="mt-1 inline-flex items-center gap-0.5 text-[10px] font-bold leading-none opacity-90">
                        <StateSymbol state={state} />
                        <span className="sr-only">{STATE_LABELS[state]}</span>
                      </span>
                    </Link>
                  </div>
                );
              })}
            </div>

            {/* Accessible status legend (color paired with symbol + text + count) */}
            <div className="border-t-2 border-rule pt-3 grid grid-cols-2 gap-2 text-xs">
              {(["act_now", "due", "fine", "inactive"] as HerdCellState[]).map(
                (st) => (
                  <div key={st} className="flex items-center gap-2 min-w-0">
                    <span
                      className={cn(
                        "inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-sm border-2",
                        CELL_STYLES[st]
                      )}
                      aria-hidden="true"
                    >
                      <StateSymbol state={st} />
                    </span>
                    <span className="font-semibold text-ink truncate">
                      {STATE_LABELS[st]}{" "}
                      <span className="text-muted-foreground tabular-nums">
                        ({counts[st]})
                      </span>
                    </span>
                  </div>
                )
              )}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
