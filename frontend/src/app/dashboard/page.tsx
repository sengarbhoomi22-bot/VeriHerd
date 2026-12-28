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
import {
  formatDate,
  formatHousingTypeLabel,
  useLanguage,
  useTranslations,
} from "@/i18n";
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
  const t = useTranslations();
  const { language, locale } = useLanguage();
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
        return { data: null, error: t.dashboard.requestFailed, status: null };
      };

      setFarm(unwrap(results[0]));
      setAnimals(unwrap(results[1]));
      setCases(unwrap(results[2]));
      setReminders(unwrap(results[3]));
      setTiers(unwrap(results[4]));
      setCalves(unwrap(results[5]));
      setLoading(false);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [selectedFarmId]
    // t.dashboard is stable from useTranslations hook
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
        `${t.dashboard.overdueSyncComplete} ${res.overdue_cases_marked} ${t.dashboard.casesMarked} ${res.reminders_created} ${t.dashboard.remindersCreated}`
      );
      await loadDashboard();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.dashboard.failedToSyncOverdue
      );
    } finally {
      setSyncing(false);
    }
  };

  const handleAcknowledge = async (reminderId: string) => {
    setAcknowledgingId(reminderId);
    try {
      await vatasaraApi.recovery.acknowledgeReminder(reminderId);
      toast.success(t.dashboard.reminderAcknowledged);
      await loadDashboard();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.dashboard.unableToAcknowledge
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
        t,
        locale,
      }),
    [animals.data, calves.data, cases.data, reminders.data, t, locale]
  );

  if (!selectedFarmId) {
    const hasNoFarms = farmMemberships.length === 0;
    return (
      <EmptyFarmState
        title={
          hasNoFarms
            ? `${t.dashboard.welcomeTo} ${BRAND.name} ${t.dashboard.noFarmLinkedYet}`
            : t.dashboard.noActiveFarmSelected
        }
        description={
          hasNoFarms
            ? t.dashboard.accountStartsZero
            : t.dashboard.selectAccessibleFarm
        }
        action={
          <div className="flex flex-col items-center gap-3">
            {hasNoFarms && user?.id && (
              <div className="flex flex-wrap items-center justify-center gap-2 rounded-sm border border-rule-strong bg-canvas px-3 py-2 text-xs">
                <span className="font-semibold text-muted-foreground">
                  {t.dashboard.yourUserId}
                </span>
                <code className="font-mono text-ink break-all">{user.id}</code>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    void navigator.clipboard?.writeText(user.id);
                    toast.success(t.dashboard.userIdCopied);
                  }}
                >
                  {t.dashboard.copy}
                </Button>
              </div>
            )}
            <Button asChild size="touch" variant="forest">
              <Link href="/settings">
                {hasNoFarms ? t.dashboard.registerFirstFarm : t.dashboard.openFarmSettings}
              </Link>
            </Button>
          </div>
        }
      />
    );
  }

  if (loading && !farm.data && !animals.data && !farm.error) {
    return <LoadingState label={t.dashboard.loadingPriorities} />;
  }

  const isForbidden = farm.status === 403 || farm.status === 404;
  if (isForbidden && farm.error) {
    return (
      <ErrorState
        title={t.dashboard.farmAccessDenied}
        message={farm.error}
        onRetry={() => void loadDashboard()}
      />
    );
  }

  const taskDataHasError = Boolean(cases.error || reminders.error);
  const latestTier = tiers.data?.items[0] ?? null;
  const todayLabel = formatDate(new Date(), language, {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });

  const headline = taskDataHasError
    ? t.dashboard.tasksUnavailable
    : todayModel.animalsNeedingAttentionCount > 0
    ? `${todayModel.animalsNeedingAttentionCount} ${
        todayModel.animalsNeedingAttentionCount === 1 ? t.dashboard.animalNeeds : t.dashboard.animalsNeed
      } ${t.dashboard.attention}`
    : todayModel.groups.this_week.length > 0
    ? `${todayModel.groups.this_week.length} ${t.dashboard.upcoming} ${
        todayModel.groups.this_week.length === 1 ? t.dashboard.item : t.dashboard.items
      } ${t.dashboard.thisWeek}`
    : t.dashboard.noUrgentTasks;

  const farmMeta = farm.data
    ? [
        farm.data.region,
        `${t.dashboard.housing} ${formatHousingTypeLabel(farm.data.housing_type, t)}`,
        farm.data.is_active ? t.dashboard.activeFarm : t.dashboard.inactiveFarm,
      ]
        .filter(Boolean)
        .join(" · ")
    : farm.error ?? t.dashboard.farmDetailsLoading;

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
                {todayModel.actNowAnimalCount} {t.dashboard.actNow}
              </Badge>
            )}
          </div>
          <p className="text-xs sm:text-sm font-medium text-muted-foreground truncate">
            {farm.data?.name ?? t.dashboard.selectedFarm} · {farmMeta}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0 no-print">
          <span className="text-xs font-bold text-ink tabular-nums mr-1">
            {todayLabel}
          </span>
          {selectedFarmRole && (
            <Badge variant="success" className="uppercase">
              {t.dashboard.role} {selectedFarmRole}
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
              {syncing ? t.dashboard.syncing : t.dashboard.syncOverdue}
            </Button>
          )}
          <Button
            size="sm"
            variant="ghost"
            onClick={() => void loadDashboard()}
            disabled={loading}
          >
            {t.dashboard.refresh}
          </Button>
        </div>
      </div>

      {/* Section-level error alerts (never silently convert errors to 0) */}
      {(farm.error || cases.error || reminders.error || animals.error) && (
        <div className="space-y-2">
          {farm.error && <ErrorState title={t.dashboard.farmDetailsUnavailable} message={farm.error} onRetry={() => void loadDashboard()} />}
          {cases.error && <ErrorState title={t.dashboard.recoveryCasesUnavailable} message={cases.error} onRetry={() => void loadDashboard()} />}
          {reminders.error && <ErrorState title={t.dashboard.remindersUnavailable} message={reminders.error} onRetry={() => void loadDashboard()} />}
          {animals.error && <ErrorState title={t.dashboard.animalListUnavailable} message={animals.error} onRetry={() => void loadDashboard()} />}
        </div>
      )}

      {/* Compact operational context bar (real backend values only) */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <Card className="bg-surface border-l-4 border-l-header">
          <CardContent className="p-3.5 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
                {t.dashboard.latestWelfareTier}
              </p>
              <div className="mt-1 flex flex-wrap items-center gap-1.5">
                <span className="font-display text-xl font-extrabold text-ink capitalize">
                  {tiers.error
                    ? t.dashboard.unavailable
                    : latestTier
                    ? latestTier.tier.replace(/_/g, " ")
                    : t.dashboard.notRecorded}
                </span>
                {latestTier?.critical_floor_breached && (
                  <Badge variant="danger">{t.dashboard.floorBreached}</Badge>
                )}
              </div>
              {latestTier && (
                <p className="text-[11px] text-muted-foreground mt-0.5 tabular-nums">
                  {t.dashboard.periodEnding} {formatShortDate(latestTier.period_end, locale)}
                </p>
              )}
            </div>
            <Link
              href="/welfare"
              className="text-xs font-bold text-header underline underline-offset-4 hover:text-ink shrink-0"
            >
              {t.dashboard.view}
            </Link>
          </CardContent>
        </Card>

        <Card className="bg-surface border-l-4 border-l-accent-gold">
          <CardContent className="p-3.5 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
                {t.dashboard.openRecoveryReminders}
              </p>
              <p className="mt-1 font-display text-xl font-extrabold text-ink tabular-nums">
                {cases.error || reminders.error
                  ? t.dashboard.unavailable
                  : `${todayModel.groups.now.length + todayModel.groups.today.length} ${t.dashboard.urgent} / ${todayModel.totalTasks} ${t.dashboard.total}`}
              </p>
              <p className="text-[11px] text-muted-foreground mt-0.5">
                {t.dashboard.fromActiveFarmQueue}
              </p>
            </div>
            <Link
              href="/recovery"
              className="text-xs font-bold text-header underline underline-offset-4 hover:text-ink shrink-0"
            >
              {t.dashboard.open}
            </Link>
          </CardContent>
        </Card>

        <Card className="bg-surface border-l-4 border-l-rule-strong">
          <CardContent className="p-3.5 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
                {t.dashboard.registeredCalves}
              </p>
              <p className="mt-1 font-display text-xl font-extrabold text-ink tabular-nums">
                {calves.error ? t.dashboard.unavailable : (calves.data?.total ?? "—")}
              </p>
              {calves.data && (
                <p className="text-[11px] text-muted-foreground mt-0.5 tabular-nums">
                  {
                    calves.data.items.filter(
                      (c) => c.registration_status === "listed_for_adoption"
                    ).length
                  }{" "}
                  {t.dashboard.listedForAdoption}
                </p>
              )}
            </div>
            <Link
              href="/calfcare"
              className="text-xs font-bold text-header underline underline-offset-4 hover:text-ink shrink-0"
            >
              {t.dashboard.calfCare}
            </Link>
          </CardContent>
        </Card>
      </div>

      {/* Main Two-Column Layout: Action List (left) + Herd Status Grid (right) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_340px] xl:grid-cols-[1fr_372px] items-start">
        <div className="min-w-0 space-y-5">
          {!canAcknowledge && todayModel.groups.now.some((i) => i.source === "reminder") && (
            <Alert variant="info">
              {t.dashboard.readOnlyAcknowledge} (<strong>{selectedFarmRole}</strong>) {t.dashboard.isReadOnly}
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
                {t.dashboard.quickWorkflows}
              </p>
              <div className="grid grid-cols-2 gap-2">
                <Button asChild variant="outline" size="sm" className="justify-start">
                  <Link href="/welfare">
                    <ShieldCheck className="h-3.5 w-3.5 text-header" aria-hidden="true" />
                    {t.dashboard.welfare}
                  </Link>
                </Button>
                <Button asChild variant="outline" size="sm" className="justify-start">
                  <Link href="/reproductive-care">
                    <HeartPulse className="h-3.5 w-3.5 text-header" aria-hidden="true" />
                    {t.dashboard.breeding}
                  </Link>
                </Button>
                <Button asChild variant="outline" size="sm" className="justify-start">
                  <Link href="/recovery">
                    <Stethoscope className="h-3.5 w-3.5 text-header" aria-hidden="true" />
                    {t.dashboard.recovery}
                  </Link>
                </Button>
                <Button asChild variant="outline" size="sm" className="justify-start">
                  <Link href="/calfcare">
                    <HeartHandshake className="h-3.5 w-3.5 text-header" aria-hidden="true" />
                    {t.dashboard.adoption}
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
                    {t.dashboard.milkBatchTraceability}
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
