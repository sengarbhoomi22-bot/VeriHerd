"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Bell,
  CheckCircle2,
  HeartHandshake,
  HeartPulse,
  PawPrint,
  RefreshCw,
  ShieldCheck,
  Stethoscope,
  Video,
  ArrowRight,
} from "lucide-react";
import { toast } from "sonner";
import { BRAND } from "@/lib/brand";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type {
  AnimalListResponse,
  CalfListResponse,
  FarmResponse,
  RecoveryCaseListResponse,
  ReminderJobListResponse,
  WelfareTierListResponse,
} from "@/types/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  EmptyFarmState,
  ErrorState,
  LoadingState,
} from "@/components/shared/state-views";

interface SectionResult<T> {
  data: T | null;
  error: string | null;
}

export default function DashboardPage() {
  const { user, farmMemberships, selectedFarmId, selectedFarmRole } = useAuth();
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);

  const [farm, setFarm] = useState<SectionResult<FarmResponse>>({ data: null, error: null });
  const [animals, setAnimals] = useState<SectionResult<AnimalListResponse>>({ data: null, error: null });
  const [cases, setCases] = useState<SectionResult<RecoveryCaseListResponse>>({ data: null, error: null });
  const [reminders, setReminders] = useState<SectionResult<ReminderJobListResponse>>({ data: null, error: null });
  const [tiers, setTiers] = useState<SectionResult<WelfareTierListResponse>>({ data: null, error: null });
  const [calves, setCalves] = useState<SectionResult<CalfListResponse>>({ data: null, error: null });

  const loadDashboard = useCallback(async (signal?: AbortSignal) => {
    if (!selectedFarmId) return;
    setLoading(true);
    const results = await Promise.allSettled([
      vatasaraApi.farms.get(selectedFarmId, signal),
      vatasaraApi.animals.listForFarm(selectedFarmId, { limit: 100, offset: 0 }, signal),
      vatasaraApi.recovery.listFarmCases(selectedFarmId, { limit: 50, offset: 0 }, signal),
      vatasaraApi.recovery.listReminders(selectedFarmId, { limit: 50, offset: 0 }, signal),
      vatasaraApi.welfare.listFarmTiers(selectedFarmId, { limit: 10, offset: 0 }, signal),
      vatasaraApi.calfcare.listFarmCalves(selectedFarmId, { limit: 50, offset: 0 }, signal),
    ]);

    if (signal?.aborted) return;

    const unwrap = <T,>(r: PromiseSettledResult<T>): SectionResult<T> => {
      if (r.status === "fulfilled") return { data: r.value, error: null };
      if (r.reason instanceof DOMException && r.reason.name === "AbortError") {
        return { data: null, error: null };
      }
      return {
        data: null,
        error: r.reason instanceof ApiError ? r.reason.detail : "Request failed.",
      };
    };

    setFarm(unwrap(results[0]));
    setAnimals(unwrap(results[1]));
    setCases(unwrap(results[2]));
    setReminders(unwrap(results[3]));
    setTiers(unwrap(results[4]));
    setCalves(unwrap(results[5]));
    setLoading(false);
  }, [selectedFarmId]);

  useEffect(() => {
    const ac = new AbortController();
    void loadDashboard(ac.signal);
    return () => ac.abort();
  }, [loadDashboard]);

  const canSyncOrAck =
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
        `Overdue sync complete: ${res.overdue_cases_marked} cases, ${res.reminders_created} reminders`
      );
      await loadDashboard();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to sync overdue reminders.");
    } finally {
      setSyncing(false);
    }
  };

  const handleAcknowledge = async (reminderId: string) => {
    try {
      await vatasaraApi.recovery.acknowledgeReminder(reminderId);
      toast.success("Reminder acknowledged");
      await loadDashboard();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Unable to acknowledge reminder.");
    }
  };

  if (!selectedFarmId) {
    const hasNoFarms = farmMemberships.length === 0;
    return (
      <EmptyFarmState
        title={hasNoFarms ? `Welcome to ${BRAND.name} — no farm linked yet` : "No active farm selected"}
        description={
          hasNoFarms
            ? "Your account starts with zero automatic farm or admin roles. Register your first independent farm explicitly in Settings, or share your User ID with an existing farm owner (or platform administrator for vet/inspector roles) to be granted access."
            : "Select an accessible farm from the top bar, or register a new farm in Settings."
        }
        action={
          <div className="flex flex-col items-center gap-2.5">
            {hasNoFarms && user?.id && (
              <div className="flex items-center gap-2 rounded-md border border-border bg-warm/70 px-3 py-1.5 text-[11px]">
                <span className="text-muted-foreground">Your User ID:</span>
                <code className="font-mono text-charcoal">{user.id}</code>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="h-6 px-2 text-[11px]"
                  onClick={() => {
                    void navigator.clipboard?.writeText(user.id);
                    toast.success("User ID copied");
                  }}
                >
                  Copy
                </Button>
              </div>
            )}
            <Button asChild size="sm" className="bg-forest text-white hover:bg-deep-green">
              <Link href="/settings">
                {hasNoFarms ? "Register First Farm" : "Open Farm Settings"}
              </Link>
            </Button>
          </div>
        }
      />
    );
  }

  if (loading && !farm.data && !animals.data) {
    return <LoadingState label="Loading selected farm operational overview..." />;
  }

  const latestTier = tiers.data?.items[0] ?? null;
  const openCases =
    cases.data?.items.filter((c) => c.status !== "completed") ?? [];
  const pendingReminders =
    reminders.data?.items.filter(
      (r) => r.status === "pending" || r.status === "dispatched"
    ) ?? [];

  return (
    <div className="space-y-5">
      {/* Farm Overview Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-md border border-border bg-white p-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold text-charcoal">
              {farm.data?.name ?? "Selected Farm"}
            </h2>
            {farm.data && (
              <Badge variant="outline" className="text-[11px]">
                {farm.data.is_active ? "active" : "inactive"}
              </Badge>
            )}
            {selectedFarmRole && (
              <Badge className="bg-sage-soft text-deep-green border-0 text-[11px]">
                Role: {selectedFarmRole}
              </Badge>
            )}
          </div>
          <p className="text-xs text-muted-foreground mt-0.5">
            {farm.data
              ? [farm.data.region, farm.data.address_text, `Housing: ${farm.data.housing_type}`]
                  .filter(Boolean)
                  .join(" · ")
              : farm.error ?? "Loading farm details..."}
          </p>
        </div>

        <div className="flex items-center gap-2">
          {canSyncOrAck && (
            <Button
              size="sm"
              variant="outline"
              onClick={handleSyncOverdue}
              disabled={syncing}
            >
              <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${syncing ? "animate-spin" : ""}`} />
              Sync Overdue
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

      {farm.error && <ErrorState message={farm.error} onRetry={() => void loadDashboard()} />}

      {/* KPI Strip — only real backend totals, never 0 on error */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="border-border bg-white">
          <CardContent className="p-4">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Registered Animals</span>
              <PawPrint className="h-4 w-4 text-forest" />
            </div>
            <div className="mt-2 text-2xl font-semibold text-charcoal">
              {animals.error ? "Unavailable" : (animals.data?.total ?? "—")}
            </div>
            <Link
              href="/animals"
              className="mt-2 inline-flex items-center text-[11px] font-medium text-forest hover:underline"
            >
              View herd <ArrowRight className="h-3 w-3 ml-1" />
            </Link>
          </CardContent>
        </Card>

        <Card className="border-border bg-white">
          <CardContent className="p-4">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Active Recovery Cases</span>
              <Stethoscope className="h-4 w-4 text-mustard" />
            </div>
            <div className="mt-2 text-2xl font-semibold text-charcoal">
              {cases.error ? "Unavailable" : openCases.length}
            </div>
            <Link
              href="/recovery"
              className="mt-2 inline-flex items-center text-[11px] font-medium text-forest hover:underline"
            >
              Open recovery queue <ArrowRight className="h-3 w-3 ml-1" />
            </Link>
          </CardContent>
        </Card>

        <Card className="border-border bg-white">
          <CardContent className="p-4">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Pending Reminders</span>
              <Bell className="h-4 w-4 text-amber-muted" />
            </div>
            <div className="mt-2 text-2xl font-semibold text-charcoal">
              {reminders.error ? "Unavailable" : pendingReminders.length}
            </div>
            <Link
              href="/recovery?tab=reminders"
              className="mt-2 inline-flex items-center text-[11px] font-medium text-forest hover:underline"
            >
              Review reminders <ArrowRight className="h-3 w-3 ml-1" />
            </Link>
          </CardContent>
        </Card>

        <Card className="border-border bg-white">
          <CardContent className="p-4">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Latest Welfare Tier</span>
              <ShieldCheck className="h-4 w-4 text-forest" />
            </div>
            <div className="mt-2 text-lg font-semibold text-charcoal capitalize">
              {tiers.error
                ? "Unavailable"
                : latestTier
                ? latestTier.tier.replace(/_/g, " ")
                : "Not Recorded"}
            </div>
            <Link
              href="/welfare"
              className="mt-2 inline-flex items-center text-[11px] font-medium text-forest hover:underline"
            >
              Welfare assessments <ArrowRight className="h-3 w-3 ml-1" />
            </Link>
          </CardContent>
        </Card>
      </div>

      {/* Attention Required & Quick Workflows */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card className="border-border bg-white">
          <CardHeader className="pb-2 flex flex-row items-center justify-between">
            <CardTitle className="text-sm font-semibold">
              Attention Required (Reminders &amp; Recovery)
            </CardTitle>
            <Badge variant="outline" className="text-[11px]">
              {pendingReminders.length} pending
            </Badge>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {reminders.error ? (
              <ErrorState message={reminders.error} />
            ) : pendingReminders.length === 0 ? (
              <p className="text-xs text-muted-foreground py-4">
                No pending or dispatched reminders recorded for this farm.
              </p>
            ) : (
              pendingReminders.slice(0, 6).map((rem) => (
                <div
                  key={rem.id}
                  className="flex items-center justify-between gap-3 rounded-md border border-border bg-warm/60 px-3 py-2"
                >
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-charcoal truncate">
                      {rem.reminder_type.replace(/_/g, " ")} ·{" "}
                      <span className="font-mono text-[11px] text-muted-foreground">
                        {(rem.followup_id ?? "—").slice(0, 8)}
                      </span>
                    </p>
                    <p className="text-[11px] text-muted-foreground">
                      Scheduled: {new Date(rem.scheduled_for).toLocaleString()} · Status:{" "}
                      {rem.status}
                    </p>
                  </div>
                  {canAcknowledge && (
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-7 text-xs shrink-0"
                      onClick={() => void handleAcknowledge(rem.id)}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5 mr-1 text-forest" />
                      Acknowledge
                    </Button>
                  )}
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card className="border-border bg-white">
          <CardHeader className="pb-2 flex flex-row items-center justify-between">
            <CardTitle className="text-sm font-semibold">
              Open Recovery Cases &amp; Farm Modules
            </CardTitle>
            <Badge variant="outline" className="text-[11px]">
              {calves.data ? `${calves.data.total} calves` : "Calves"}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-3">
            {cases.error ? (
              <ErrorState message={cases.error} />
            ) : openCases.length === 0 ? (
              <p className="text-xs text-muted-foreground py-2">
                No active recovery cases recorded for this farm.
              </p>
            ) : (
              <div className="space-y-2">
                {openCases.slice(0, 4).map((c) => (
                  <div
                    key={c.id}
                    className="flex items-center justify-between rounded-md border border-border px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-medium text-charcoal">
                        Animal {c.animal_id.slice(0, 8)}
                      </span>
                      <span className="text-muted-foreground ml-2">
                        Status: {c.status.replace(/_/g, " ")}
                        {c.due_date ? ` · Due ${c.due_date}` : ""}
                      </span>
                    </div>
                    <Link
                      href={`/animals/${c.animal_id}`}
                      className="text-forest font-medium hover:underline"
                    >
                      Profile
                    </Link>
                  </div>
                ))}
              </div>
            )}

            <div className="grid grid-cols-2 gap-2 pt-2 border-t border-border">
              <Button asChild variant="outline" size="sm" className="justify-start text-xs">
                <Link href="/reproductive-care">
                  <HeartPulse className="h-3.5 w-3.5 mr-2 text-forest" />
                  Breeding Events
                </Link>
              </Button>
              <Button asChild variant="outline" size="sm" className="justify-start text-xs">
                <Link href="/calfcare">
                  <HeartHandshake className="h-3.5 w-3.5 mr-2 text-forest" />
                  Calf Care
                </Link>
              </Button>
              <Button asChild variant="outline" size="sm" className="justify-start text-xs">
                <Link href="/smart-shed">
                  <Video className="h-3.5 w-3.5 mr-2 text-forest" />
                  Smart Shed
                </Link>
              </Button>
              <Button asChild variant="outline" size="sm" className="justify-start text-xs">
                <Link href="/welfare">
                  <ShieldCheck className="h-3.5 w-3.5 mr-2 text-forest" />
                  Welfare Tiers
                </Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
