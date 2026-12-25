"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  HeartHandshake,
  HeartPulse,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Stethoscope,
} from "lucide-react";
import { toast } from "sonner";
import { BRAND } from "@/lib/brand";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import { buildTodayModel, formatShortDate } from "@/lib/today-tasks";
import type {
  AnimalListResponse,
  CalfListResponse,
  FarmResponse,
  RecoveryCaseListResponse,
  ReminderJobListResponse,
  WelfareTierListResponse,
} from "@/types/api";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  EmptyFarmState,
  ErrorState,
  LoadingState,
} from "@/components/shared/state-views";
import { HerdStatusGrid } from "@/components/dashboard/herd-status-grid";
import { TodayActionList } from "@/components/dashboard/today-action-list";

interface SectionResult<T> {
  data: T | null;
  error: string | null;
  status: number | null;
}

const EMPTY_SECTION = { data: null, error: null, status: null };

export default function DashboardPage() {
  const { user, farmMemberships, selectedFarmId, selectedFarmRole } = useAuth();
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [acknowledgingId, setAcknowledgingId] = useState<string | null>(null);

  const [farm, setFarm] = useState<SectionResult<FarmResponse>>(EMPTY_SECTION);
  const [animals, setAnimals] = useState<SectionResult<AnimalListResponse>>(EMPTY_SECTION);
  const [cases, setCases] = useState<SectionResult<RecoveryCaseListResponse>>(EMPTY_SECTION);
  const [reminders, setReminders] = useState<SectionResult<ReminderJobListResponse>>(EMPTY_SECTION);
  const [tiers, setTiers] = useState<SectionResult<WelfareTierListResponse>>(EMPTY_SECTION);
  const [calves, setCalves] = useState<SectionResult<CalfListResponse>>(EMPTY_SECTION);

  // Clear previous farm's data immediately when switching farms so stale counts never flash.
  useEffect(() => {
    setFarm(EMPTY_SECTION);
    setAnimals(EMPTY_SECTION);
    setCases(EMPTY_SECTION);
    setReminders(EMPTY_SECTION);
    setTiers(EMPTY_SECTION);
    setCalves(EMPTY_SECTION);
  }, [selectedFarmId]);

  const loadDashboard = useCallback(
    async (signal?: AbortSignal) => {
      if (!selectedFarmId) return;
      setLoading(true);
      const results = await Promise.allSettled([
        vatasaraApi.farms.get(selectedFarmId, signal),
        vatasaraApi.animals.listForFarm(
          selectedFarmId,
          { limit: 100, offset: 0 },
          signal
        ),
        vatasaraApi.recovery.listFarmCases(
          selectedFarmId,
          { limit: 100, offset: 0 },
          signal
        ),
        vatasaraApi.recovery.listReminders(
          selectedFarmId,
          { limit: 100, offset: 0 },
          signal
        ),
        vatasaraApi.welfare.listFarmTiers(
          selectedFarmId,
          { limit: 1, offset: 0 },
          signal
        ),
        vatasaraApi.calfcare.listFarmCalves(
          selectedFarmId,
          { limit: 100, offset: 0 },
          signal
        ),
      ]);

      if (signal?.aborted) return;

      const unwrap = <T,>(r: PromiseSettledResult<T>): SectionResult<T> => {
        if (r.status === "fulfilled") {
          return { data: r.value, error: null, status: 200 };
        }
        if (r.reason instanceof DOMException && r.reason.name === "AbortError") {
          return { data: null, error: null, status: null };
        }
        if (r.reason instanceof ApiError) {
          return { data: null, error: r.reason.detail, status: r.reason.status };
        }
        return { data: null, error: "Request failed.", status: null };
      };

      setFarm(unwrap(results[0]));
      setAnimals(unwrap(results[1]));
      setCases(unwrap(results[2]));
      setReminders(unwrap(results[3]));
      setTiers(unwrap(results[4]));
      setCalves(unwrap(results[5]));
      setLoading(false);
    },
    [selectedFarmId]
  );

  useEffect(() => {
    const ac = new AbortController();
    void loadDashboard(ac.signal);
    return () => ac.abort();
  }, [loadDashboard]);

  const canSync =
    selectedFarmRole === "owner" ||
    selectedFarmRole === "farmer" ||
    selectedFarmRole === "veterinarian";
  const canAcknowledge =
    selectedFarmRole === "owner" || selectedFarmRole === "veterinarian";

  const handleSyncOverdue = async () => {
    if (!selectedFarmId) return;
    setSyncing(true);
    try {
      const res = await vatasaraApi.recovery.syncOverdueReminders(selectedFarmId);
      toast.success(
        `Overdue sync complete: ${res.overdue_cases_marked} cases marked, ${res.reminders_created} reminders created`
      );
      await loadDashboard();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to sync overdue reminders."
      );
    } finally {
      setSyncing(false);
    }
  };

  const handleAcknowledge = async (reminderId: string) => {
    setAcknowledgingId(reminderId);
    try {
      await vatasaraApi.recovery.acknowledgeReminder(reminderId);
      toast.success("Reminder acknowledged");
      await loadDashboard();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Unable to acknowledge reminder."
      );
    } finally {
      setAcknowledgingId(null);
    }
  };

  const todayModel = useMemo(
    () =>
      buildTodayModel({
        animals: animals.data?.items ?? [],
        cases: cases.data?.items ?? [],
        reminders: reminders.data?.items ?? [],
        calves: calves.data?.items ?? [],
      }),
    [animals.data, calves.data, cases.data, reminders.data]
  );

  if (!selectedFarmId) {
    const hasNoFarms = farmMemberships.length === 0;
    return (
      <EmptyFarmState
        title={
          hasNoFarms
            ? `Welcome to ${BRAND.name} — no farm linked yet`
            : "No active farm selected"
        }
        description={
          hasNoFarms
            ? "Your account starts with zero automatic farm or admin roles. Register your first independent farm explicitly in Settings, or share your User ID with an existing farm owner (or platform administrator for vet/inspector roles) to be granted access."
            : "Select an accessible farm from the top bar, or register a new farm in Settings."
        }
        action={
          <div className="flex flex-col items-center gap-3">
            {hasNoFarms && user?.id && (
              <div className="flex flex-wrap items-center justify-center gap-2 rounded-sm border border-rule-strong bg-canvas px-3 py-2 text-xs">
                <span className="font-semibold text-muted-foreground">
                  Your User ID:
                </span>
                <code className="font-mono text-ink break-all">{user.id}</code>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    void navigator.clipboard?.writeText(user.id);
                    toast.success("User ID copied");
                  }}
                >
                  Copy
                </Button>
              </div>
            )}
            <Button asChild size="touch" variant="forest">
              <Link href="/settings">
                {hasNoFarms ? "Register First Farm" : "Open Farm Settings"}
              </Link>
            </Button>
          </div>
        }
      />
    );
  }

  if (loading && !farm.data && !animals.data && !farm.error) {
    return <LoadingState label="Loading today's farm priorities..." />;
  }

  const isForbidden = farm.status === 403 || farm.status === 404;
  if (isForbidden && farm.error) {
    return (
      <ErrorState
        title="Farm access denied or unavailable"
        message={farm.error}
        onRetry={() => void loadDashboard()}
      />
    );
  }

  const taskDataHasError = Boolean(cases.error || reminders.error);
  const latestTier = tiers.data?.items[0] ?? null;
  const todayLabel = new Date().toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });

  const headline = taskDataHasError
    ? "Today's tasks unavailable"
    : todayModel.animalsNeedingAttentionCount > 0
    ? `${todayModel.animalsNeedingAttentionCount} ${
        todayModel.animalsNeedingAttentionCount === 1 ? "animal needs" : "animals need"
      } attention`
    : todayModel.groups.this_week.length > 0
    ? `${todayModel.groups.this_week.length} upcoming ${
        todayModel.groups.this_week.length === 1 ? "item" : "items"
      } this week`
    : "No urgent tasks today";

  const farmMeta = farm.data
    ? [
        farm.data.region,
        `Housing: ${farm.data.housing_type}`,
        farm.data.is_active ? "Active farm" : "Inactive farm",
      ]
        .filter(Boolean)
        .join(" · ")
    : farm.error ?? "Farm details loading…";

  return (
    <div className="space-y-6">
      {/* Page Headline & Date Context (design_new.md §5.1) */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between border-b-2 border-ink pb-3.5">
        <div className="space-y-1.5 min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="font-display text-[30px] sm:text-[38px] font-extrabold leading-none tracking-tight text-ink">
              {headline}
            </h1>
            {!taskDataHasError && todayModel.actNowAnimalCount > 0 && (
              <Badge variant="danger">
                <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                {todayModel.actNowAnimalCount} act now
              </Badge>
            )}
          </div>
          <p className="text-xs sm:text-sm font-medium text-muted-foreground truncate">
            {farm.data?.name ?? "Selected Farm"} · {farmMeta}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0 no-print">
          <span className="text-xs font-bold text-ink tabular-nums mr-1">
            {todayLabel}
          </span>
          {selectedFarmRole && (
            <Badge variant="success" className="uppercase">
              Role: {selectedFarmRole}
            </Badge>
          )}
          {canSync && (
            <Button
              size="sm"
              variant="outline"
              onClick={handleSyncOverdue}
              disabled={syncing}
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
              {syncing ? "Syncing..." : "Sync overdue"}
            </Button>
          )}
          <Button
            size="sm"
            variant="ghost"
            onClick={() => void loadDashboard()}
            disabled={loading}
          >
            Refresh
          </Button>
        </div>
      </div>

      {/* Section-level error alerts (never silently convert errors to 0) */}
      {(farm.error || cases.error || reminders.error || animals.error) && (
        <div className="space-y-2">
          {farm.error && <ErrorState title="Farm details unavailable" message={farm.error} onRetry={() => void loadDashboard()} />}
          {cases.error && <ErrorState title="Recovery cases unavailable" message={cases.error} onRetry={() => void loadDashboard()} />}
          {reminders.error && <ErrorState title="Reminders unavailable" message={reminders.error} onRetry={() => void loadDashboard()} />}
          {animals.error && <ErrorState title="Animal list unavailable" message={animals.error} onRetry={() => void loadDashboard()} />}
        </div>
      )}

      {/* Compact operational context bar (real backend values only) */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <Card className="bg-surface border-l-4 border-l-header">
          <CardContent className="p-3.5 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
                Latest Welfare Tier
              </p>
              <div className="mt-1 flex flex-wrap items-center gap-1.5">
                <span className="font-display text-xl font-extrabold text-ink capitalize">
                  {tiers.error
                    ? "Unavailable"
                    : latestTier
                    ? latestTier.tier.replace(/_/g, " ")
                    : "Not recorded"}
                </span>
                {latestTier?.critical_floor_breached && (
                  <Badge variant="danger">Floor breached</Badge>
                )}
              </div>
              {latestTier && (
                <p className="text-[11px] text-muted-foreground mt-0.5 tabular-nums">
                  Period ending {formatShortDate(latestTier.period_end)}
                </p>
              )}
            </div>
            <Link
              href="/welfare"
              className="text-xs font-bold text-header underline underline-offset-4 hover:text-ink shrink-0"
            >
              View
            </Link>
          </CardContent>
        </Card>

        <Card className="bg-surface border-l-4 border-l-accent-gold">
          <CardContent className="p-3.5 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
                Open Recovery &amp; Reminders
              </p>
              <p className="mt-1 font-display text-xl font-extrabold text-ink tabular-nums">
                {cases.error || reminders.error
                  ? "Unavailable"
                  : `${todayModel.groups.now.length + todayModel.groups.today.length} urgent / ${todayModel.totalTasks} total`}
              </p>
              <p className="text-[11px] text-muted-foreground mt-0.5">
                From active farm recovery queue
              </p>
            </div>
            <Link
              href="/recovery"
              className="text-xs font-bold text-header underline underline-offset-4 hover:text-ink shrink-0"
            >
              Open
            </Link>
          </CardContent>
        </Card>

        <Card className="bg-surface border-l-4 border-l-rule-strong">
          <CardContent className="p-3.5 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
                Registered Calves
              </p>
              <p className="mt-1 font-display text-xl font-extrabold text-ink tabular-nums">
                {calves.error ? "Unavailable" : (calves.data?.total ?? "—")}
              </p>
              {calves.data && (
                <p className="text-[11px] text-muted-foreground mt-0.5 tabular-nums">
                  {
                    calves.data.items.filter(
                      (c) => c.registration_status === "listed_for_adoption"
                    ).length
                  }{" "}
                  listed for adoption
                </p>
              )}
            </div>
            <Link
              href="/calfcare"
              className="text-xs font-bold text-header underline underline-offset-4 hover:text-ink shrink-0"
            >
              Calf care
            </Link>
          </CardContent>
        </Card>
      </div>

      {/* Main Two-Column Layout: Action List (left) + Herd Status Grid (right) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_340px] xl:grid-cols-[1fr_372px] items-start">
        <div className="min-w-0 space-y-5">
          {!canAcknowledge && todayModel.groups.now.some((i) => i.source === "reminder") && (
            <Alert variant="info">
              Your farm role (<strong>{selectedFarmRole}</strong>) is read-only for
              reminder acknowledgements. Owner or veterinarian permission is required
              to acknowledge reminders.
            </Alert>
          )}

          <TodayActionList
            groups={todayModel.groups}
            canAcknowledge={canAcknowledge}
            acknowledgingId={acknowledgingId}
            onAcknowledge={(id) => void handleAcknowledge(id)}
            hasLoadError={taskDataHasError}
          />
        </div>

        <aside className="space-y-4 lg:sticky lg:top-20">
          <HerdStatusGrid
            entries={todayModel.herdEntries}
            totalCount={animals.data?.total ?? 0}
            error={animals.error}
          />

          <Card className="bg-surface">
            <CardContent className="p-3.5 space-y-2">
              <p className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
                Quick workflows
              </p>
              <div className="grid grid-cols-2 gap-2">
                <Button asChild variant="outline" size="sm" className="justify-start">
                  <Link href="/welfare">
                    <ShieldCheck className="h-3.5 w-3.5 text-header" aria-hidden="true" />
                    Welfare
                  </Link>
                </Button>
                <Button asChild variant="outline" size="sm" className="justify-start">
                  <Link href="/reproductive-care">
                    <HeartPulse className="h-3.5 w-3.5 text-header" aria-hidden="true" />
                    Breeding
                  </Link>
                </Button>
                <Button asChild variant="outline" size="sm" className="justify-start">
                  <Link href="/recovery">
                    <Stethoscope className="h-3.5 w-3.5 text-header" aria-hidden="true" />
                    Recovery
                  </Link>
                </Button>
                <Button asChild variant="outline" size="sm" className="justify-start">
                  <Link href="/calfcare">
                    <HeartHandshake className="h-3.5 w-3.5 text-header" aria-hidden="true" />
                    Adoption
                  </Link>
                </Button>
                <Button
                  asChild
                  variant="outline"
                  size="sm"
                  className="justify-start col-span-2"
                >
                  <Link href="/traceability">
                    <QrCode className="h-3.5 w-3.5 text-header" aria-hidden="true" />
                    Milk batch traceability
                  </Link>
                </Button>
              </div>
            </CardContent>
          </Card>
        </aside>
      </div>
    </div>
  );
}
