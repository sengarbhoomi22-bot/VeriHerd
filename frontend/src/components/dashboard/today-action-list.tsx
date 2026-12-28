"use client";

import React from "react";
import Link from "next/link";
import { AlertCircle, CheckCircle2, Clock, CalendarDays } from "lucide-react";
import { cn } from "@/lib/utils";
import { useTranslations } from "@/i18n";
import type { TaskGroupKey, TodayTaskItem } from "@/lib/today-tasks";
import { AnimalIdBadge } from "@/components/shared/animal-id-badge";
import { Button } from "@/components/ui/button";

interface TodayActionListProps {
  groups: Record<TaskGroupKey, TodayTaskItem[]>;
  canAcknowledge: boolean;
  acknowledgingId: string | null;
  onAcknowledge: (reminderId: string) => void;
  hasLoadError: boolean;
}

export function TodayActionList({
  groups,
  canAcknowledge,
  acknowledgingId,
  onAcknowledge,
  hasLoadError,
}: TodayActionListProps) {
  const t = useTranslations();
  
  const SECTION_META: Array<{
    key: TaskGroupKey;
    heading: string;
    subtitle: string;
    accentClass: string;
    badgeTone: "urgent" | "gold" | "neutral";
    Icon: React.ComponentType<{ className?: string }>;
  }> = [
    {
      key: "now",
      heading: t.dashboard.now,
      subtitle: t.dashboard.overdueSubtitle,
      accentClass: "border-b-urgent text-urgent",
      badgeTone: "urgent",
      Icon: AlertCircle,
    },
    {
      key: "today",
      heading: t.dashboard.today,
      subtitle: t.dashboard.todaySubtitle,
      accentClass: "border-b-accent-gold text-ink",
      badgeTone: "gold",
      Icon: Clock,
    },
    {
      key: "this_week",
      heading: t.dashboard.thisWeek,
      subtitle: t.dashboard.weekSubtitle,
      accentClass: "border-b-ink text-ink",
      badgeTone: "neutral",
      Icon: CalendarDays,
    },
  ];
  const totalCount =
    groups.now.length + groups.today.length + groups.this_week.length;

  if (!hasLoadError && totalCount === 0) {
    return (
      <div className="rounded-md border-2 border-ink bg-surface p-6 text-center space-y-2">
        <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-sm border-2 border-ink bg-success text-success-ink">
          <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
        </div>
        <h2 className="font-display text-2xl font-extrabold text-ink">
          {t.dashboard.allCaughtUpTitle}
        </h2>
        <p className="text-xs sm:text-sm text-muted-foreground max-w-md mx-auto">
          {t.dashboard.allCaughtUpDesc}
        </p>
        <div className="flex flex-wrap justify-center gap-2 pt-2">
          <Button asChild variant="outline" size="sm">
            <Link href="/reproductive-care">{t.dashboard.recordBreedingEvent}</Link>
          </Button>
          <Button asChild variant="outline" size="sm">
            <Link href="/animals">{t.dashboard.viewAnimals}</Link>
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {SECTION_META.map(({ key, heading, subtitle, accentClass, badgeTone, Icon }) => {
        const items = groups[key];
        if (items.length === 0) return null;

        return (
          <section key={key} aria-labelledby={`today-group-${key}`}>
            <div
              className={cn(
                "flex flex-wrap items-baseline justify-between gap-2 border-b-[3px] pb-2",
                accentClass
              )}
            >
              <div className="flex items-center gap-2">
                <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
                <h2
                  id={`today-group-${key}`}
                  className="font-display text-[22px] sm:text-2xl font-extrabold leading-none text-ink"
                >
                  {heading}
                </h2>
                <span className="ml-1 inline-flex min-w-[24px] items-center justify-center rounded-sm border border-ink bg-surface px-1.5 py-0.5 text-xs font-bold text-ink tabular-nums">
                  {items.length}
                </span>
              </div>
              <p className="text-xs text-muted-foreground">{subtitle}</p>
            </div>

            <ul className="divide-y divide-rule border-b border-rule bg-surface">
              {items.map((item) => {
                const isAckAction = item.source === "reminder" && item.reminderId;
                const showAckButton = isAckAction && canAcknowledge;
                const primaryVariant = key === "now" ? "default" : "outline";

                return (
                  <li
                    key={item.id}
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-3.5 py-3.5 hover:bg-[#FAF3E6] transition-colors"
                  >
                    <div className="flex items-start gap-3 min-w-0">
                      <AnimalIdBadge
                        code={item.animalTag}
                        fullTag={item.animalTag}
                        tone={badgeTone}
                        href={item.animalId ? `/animals/${item.animalId}` : undefined}
                        size="md"
                      />
                      <div className="min-w-0 space-y-0.5">
                        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                          {item.animalId ? (
                            <Link
                              href={`/animals/${item.animalId}`}
                              className="font-display text-[17px] font-bold text-ink hover:underline"
                            >
                              {item.animalName}
                            </Link>
                          ) : (
                            <span className="font-display text-[17px] font-bold text-ink">
                              {item.animalName}
                            </span>
                          )}
                          <span className="text-sm font-semibold text-ink/90">
                            {item.title}
                          </span>
                        </div>
                        <p className="text-xs text-muted-foreground leading-snug">
                          {item.detail}
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0 sm:pl-2">
                      {showAckButton ? (
                        <Button
                          size="touch"
                          variant={primaryVariant}
                          disabled={acknowledgingId === item.reminderId}
                          onClick={() => onAcknowledge(item.reminderId!)}
                        >
                          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                          {acknowledgingId === item.reminderId
                            ? t.dashboard.saving
                            : t.dashboard.acknowledge}
                        </Button>
                      ) : (
                        <Button asChild size="touch" variant={primaryVariant}>
                          <Link href={item.href}>
                            {isAckAction ? t.dashboard.viewReminder : item.actionLabel}
                          </Link>
                        </Button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
