"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  PawPrint,
  HeartPulse,
  CalendarClock,
  AlertTriangle,
  Plus,
  ArrowRight,
  Building2,
  Calendar,
  ShieldCheck,
  QrCode,
  ClipboardPlus,
} from "lucide-react";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { StatCard } from "@/components/shared/stat-card";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  EvidenceSourceBadge,
  SeverityBadge,
  WelfareTierBadge,
} from "@/components/shared/status-badge";
import { EthicalNotice } from "@/components/shared/ethical-notice";
import {
  RecoveryStatusChart,
  SpeciesDistributionChart,
  WelfareTrendChart,
} from "@/components/dashboard/dashboard-charts";
import { AddAnimalDialog } from "@/components/animals/add-animal-dialog";
import { formatDate, formatRelativeDays } from "@/lib/utils";

export default function DashboardPage() {
  const {
    cooperatives,
    farms,
    animals,
    recoveryCases,
    vetFollowUps,
    alerts,
    activities,
    welfareAssessments,
    selectedScopeId,
    setSelectedScopeId,
    getFilteredFarmIds,
    getFarmById,
    getAnimalById,
    activeRole,
  } = useVeriHerd();

  const [addAnimalOpen, setAddAnimalOpen] = useState(false);

  const scopeFarmIds = getFilteredFarmIds();

  const scopedFarms = useMemo(
    () => farms.filter((f) => scopeFarmIds.includes(f.id)),
    [farms, scopeFarmIds]
  );
  const scopedAnimals = useMemo(
    () => animals.filter((a) => scopeFarmIds.includes(a.farmId)),
    [animals, scopeFarmIds]
  );
  const scopedRecovery = useMemo(
    () => recoveryCases.filter((rc) => scopeFarmIds.includes(rc.farmId)),
    [recoveryCases, scopeFarmIds]
  );
  const scopedFollowUps = useMemo(
    () => vetFollowUps.filter((fu) => scopeFarmIds.includes(fu.farmId)),
    [vetFollowUps, scopeFarmIds]
  );
  const scopedAlerts = useMemo(
    () => alerts.filter((al) => scopeFarmIds.includes(al.farmId)),
    [alerts, scopeFarmIds]
  );
  const scopedActivities = useMemo(
    () => activities.filter((act) => scopeFarmIds.includes(act.farmId)),
    [activities, scopeFarmIds]
  );

  const activeRecoveryCount = scopedRecovery.filter(
    (rc) => rc.status !== "Resolved — Vet Cleared"
  ).length;
  const upcomingFollowUps = scopedFollowUps.filter(
    (fu) => fu.status === "Upcoming" || fu.status === "Overdue"
  );
  const openAttentionAlerts = scopedAlerts.filter(
    (al) => al.status === "Open" || al.status === "Assigned"
  );

  // Average welfare & data coverage across scoped farms (clearly provisional)
  const avgProvisionalScore = scopedFarms.length
    ? Math.round(
        scopedFarms.reduce((sum, f) => sum + f.provisionalWelfareScore, 0) /
          scopedFarms.length
      )
    : 0;
  const avgCoverage = scopedFarms.length
    ? Math.round(
        scopedFarms.reduce((sum, f) => sum + f.dataCoveragePercent, 0) /
          scopedFarms.length
      )
    : 0;

  // Aggregated monthly trend across scoped farms
  const trendData = useMemo(() => {
    const relevant = welfareAssessments.filter((w) => scopeFarmIds.includes(w.farmId));
    if (relevant.length === 0) return [];
    const months = relevant[0].monthlyTrend.map((m) => m.month);
    return months.map((month, idx) => {
      const avgOverall = Math.round(
        relevant.reduce((s, w) => s + (w.monthlyTrend[idx]?.overall ?? 0), 0) /
          relevant.length
      );
      const avgCov = Math.round(
        relevant.reduce((s, w) => s + (w.monthlyTrend[idx]?.coverage ?? 0), 0) /
          relevant.length
      );
      return { month, overall: avgOverall, coverage: avgCov };
    });
  }, [welfareAssessments, scopeFarmIds]);

  const recoveryChartData = useMemo(() => {
    const counts = {
      "Active Care": 0,
      Monitoring: 0,
      "Follow-up Due": 0,
      "Vet Cleared": 0,
    };
    scopedRecovery.forEach((rc) => {
      if (rc.status === "Open — Active Care") counts["Active Care"]++;
      else if (rc.status === "Monitoring Progress") counts["Monitoring"]++;
      else if (rc.status === "Follow-up Scheduled") counts["Follow-up Due"]++;
      else counts["Vet Cleared"]++;
    });
    return [
      { status: "Active Care", count: counts["Active Care"], color: "#C28A1A" },
      { status: "Monitoring", count: counts["Monitoring"], color: "#4F7896" },
      { status: "Follow-up Due", count: counts["Follow-up Due"], color: "#A1322A" },
      { status: "Vet Cleared", count: counts["Vet Cleared"], color: "#174B3B" },
    ];
  }, [scopedRecovery]);

  const speciesChartData = useMemo(() => {
    const cows = scopedAnimals.filter((a) => a.species === "Cow").length;
    const buffaloes = scopedAnimals.filter((a) => a.species === "Buffalo").length;
    return [
      { name: "Cows (Indigenous & Cross)", value: cows, color: "#174B3B" },
      { name: "Buffaloes (Murrah & Mehsana)", value: buffaloes, color: "#A8B9A0" },
    ];
  }, [scopedAnimals]);

  // Reproductive status summary
  const reproBreakdown = useMemo(() => {
    const map = new Map<string, number>();
    scopedAnimals.forEach((a) => {
      map.set(a.reproductiveStatus, (map.get(a.reproductiveStatus) ?? 0) + 1);
    });
    return Array.from(map.entries()).sort((a, b) => b[1] - a[1]);
  }, [scopedAnimals]);

  return (
    <div className="space-y-6">
      {/* Top Greeting & Controls */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-1.5">
              <Calendar className="h-3.5 w-3.5 text-forest" />
              Wednesday, 23 December 2026
            </span>
            <span>·</span>
            <span>Role view: {activeRole}</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-charcoal">
            Good afternoon, Ananya
          </h1>
          <p className="text-xs sm:text-[13px] text-muted-foreground">
            Lifetime reproductive health, recovery follow-ups, and provisional welfare overview across member dairy farms.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Farm / Cooperative Selector */}
          <div className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-muted-foreground hidden sm:block" />
            <Select value={selectedScopeId} onValueChange={setSelectedScopeId}>
              <SelectTrigger className="w-[230px] bg-white h-9 text-xs">
                <SelectValue placeholder="Select farm or cooperative" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Cooperatives (4 farms)</SelectItem>
                {cooperatives.map((c) => (
                  <SelectItem key={c.id} value={c.id}>
                    {c.name}
                  </SelectItem>
                ))}
                {farms.map((f) => (
                  <SelectItem key={f.id} value={f.id}>
                    {f.name} ({f.district})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <Button size="sm" onClick={() => setAddAnimalOpen(true)}>
            <Plus className="h-4 w-4" />
            Register Animal
          </Button>
          <Button variant="outline" size="sm" asChild>
            <Link href="/reproductive-care">
              <ClipboardPlus className="h-4 w-4" />
              Log Care Event
            </Link>
          </Button>
        </div>
      </div>

      {/* Ethical & Demo Disclaimer Strip */}
      <EthicalNotice title="Prototype Demo Workspace">
        All records, provisional scores, and Smart Shed observations shown here are illustrative demo datasets. Welfare evaluation rewards prompt care and record transparency — animals are never penalized simply for becoming ill.
      </EthicalNotice>

      {/* Primary KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Registered Animals"
          value={scopedAnimals.length}
          helper={`Across ${scopedFarms.length} member farm${scopedFarms.length === 1 ? "" : "s"}`}
          icon={PawPrint}
          tone="forest"
          href="/animals"
        />
        <StatCard
          label="Active Recovery Cases"
          value={activeRecoveryCount}
          helper={`${scopedRecovery.filter((r) => r.status === "Resolved — Vet Cleared").length} recently vet-cleared`}
          icon={HeartPulse}
          tone="default"
          href="/reproductive-care"
        />
        <StatCard
          label="Upcoming Vet Follow-ups"
          value={upcomingFollowUps.length}
          helper={`${upcomingFollowUps.filter((f) => f.status === "Overdue").length} overdue scheduling reminder`}
          icon={CalendarClock}
          tone={upcomingFollowUps.some((f) => f.status === "Overdue") ? "warning" : "default"}
          href="/alerts"
        />
        <StatCard
          label="Alerts Requiring Review"
          value={openAttentionAlerts.length}
          helper={`${openAttentionAlerts.filter((a) => a.severity === "Critical").length} critical · ${openAttentionAlerts.filter((a) => a.evidenceSource === "Simulated").length} simulated`}
          icon={AlertTriangle}
          tone={openAttentionAlerts.some((a) => a.severity === "Critical") ? "danger" : "warning"}
          href="/alerts"
        />
      </div>

      {/* Main Analytics Row: Welfare Trend + Welfare Overview */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-start justify-between gap-2 pb-2">
            <div>
              <CardTitle>Provisional Welfare & Data Coverage Trend</CardTitle>
              <CardDescription>
                Six-month illustrative trajectory separating welfare score from evidence coverage (%).
              </CardDescription>
            </div>
            <Badge variant="warning" className="shrink-0">
              Provisional
            </Badge>
          </CardHeader>
          <CardContent>
            <WelfareTrendChart data={trendData} />
            <div className="mt-3 flex flex-wrap items-center gap-4 text-[11px] text-muted-foreground border-t border-border/60 pt-3">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-0.5 w-4 bg-forest rounded" />
                Provisional Welfare Score ({avgProvisionalScore}/100)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-0.5 w-4 border-t-2 border-dashed border-sage" />
                Data Coverage ({avgCoverage}%)
              </span>
              <Link
                href="/welfare"
                className="ml-auto inline-flex items-center gap-1 font-medium text-forest hover:underline"
              >
                Inspect 4 welfare principles
                <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          </CardContent>
        </Card>

        <Card className="flex flex-col">
          <CardHeader className="pb-3">
            <CardTitle>Welfare Overview by Farm</CardTitle>
            <CardDescription>
              Provisional tiers with independent confidence coverage.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-3">
            {scopedFarms.map((farm) => (
              <Link
                key={farm.id}
                href="/welfare"
                className="block rounded-lg border border-border/80 bg-[#FAFAF6] p-3 hover:border-sage hover:bg-white transition-all"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="text-xs font-semibold text-charcoal truncate">
                      {farm.name}
                    </p>
                    <p className="text-[11px] text-muted-foreground">
                      {farm.village}, {farm.district}
                    </p>
                  </div>
                  <span className="text-sm font-semibold text-forest tabular-nums shrink-0">
                    {farm.provisionalWelfareScore}
                    <span className="text-[10px] font-normal text-muted-foreground">/100</span>
                  </span>
                </div>
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                  <WelfareTierBadge tier={farm.welfareTier} />
                  <span className="text-[10px] text-muted-foreground tabular-nums">
                    Coverage {farm.dataCoveragePercent}% · {farm.confidenceLevel} conf.
                  </span>
                </div>
              </Link>
            ))}
          </CardContent>
        </Card>
      </div>

      {/* Middle Row: Species Distribution + Recovery Status + Reproductive Overview */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle>Distribution by Species</CardTitle>
            <CardDescription>
              Registered dairy cows and buffaloes in selected scope.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <SpeciesDistributionChart data={speciesChartData} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-start justify-between pb-2">
            <div>
              <CardTitle>Recovery Case Status</CardTitle>
              <CardDescription>
                Active care vs vet-cleared recovery outcomes.
              </CardDescription>
            </div>
            <Link
              href="/reproductive-care"
              className="text-[11px] font-medium text-forest hover:underline shrink-0"
            >
              Details
            </Link>
          </CardHeader>
          <CardContent>
            <RecoveryStatusChart data={recoveryChartData} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle>Reproductive Health Overview</CardTitle>
            <CardDescription>
              Current lifetime reproductive stage across herd.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {reproBreakdown.map(([status, count]) => {
              const pct = scopedAnimals.length
                ? Math.round((count / scopedAnimals.length) * 100)
                : 0;
              return (
                <div key={status} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-charcoal truncate pr-2">{status}</span>
                    <span className="font-semibold text-charcoal tabular-nums">
                      {count}
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full bg-muted overflow-hidden">
                    <div
                      className="h-full rounded-full bg-forest/80"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
            <div className="pt-2 border-t border-border/60 flex items-center justify-between">
              <span className="text-[11px] text-muted-foreground">
                Verified animal records
              </span>
              <span className="text-xs font-semibold text-forest tabular-nums">
                {scopedAnimals.filter((a) => a.verificationStatus === "Verified").length}/
                {scopedAnimals.length}
              </span>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Bottom Operational Row: Follow-ups + Alerts + Recent Activity */}
      <div className="grid gap-4 lg:grid-cols-3">
        {/* Upcoming Vet Follow-ups */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <div>
              <CardTitle>Upcoming Vet Follow-ups</CardTitle>
              <CardDescription>Scheduled clinical & recovery checks.</CardDescription>
            </div>
            <Link
              href="/alerts"
              className="text-xs font-medium text-forest hover:underline"
            >
              View all
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {upcomingFollowUps.length === 0 ? (
              <p className="text-xs text-muted-foreground py-4">
                No upcoming follow-ups for this selection.
              </p>
            ) : (
              upcomingFollowUps.slice(0, 4).map((fu) => {
                const animal = getAnimalById(fu.animalId);
                return (
                  <div
                    key={fu.id}
                    className="rounded-lg border border-border/80 p-3 space-y-1.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <Link
                        href={`/animals/${fu.animalId}`}
                        className="text-xs font-semibold text-charcoal hover:text-forest"
                      >
                        {animal ? `${animal.name} (${animal.id})` : fu.animalId}
                      </Link>
                      <Badge
                        variant={fu.status === "Overdue" ? "danger" : "info"}
                      >
                        {fu.status}
                      </Badge>
                    </div>
                    <p className="text-[11px] text-muted-foreground leading-snug">
                      {fu.reason}
                    </p>
                    <div className="flex items-center justify-between text-[11px] pt-1">
                      <span className="text-charcoal/80">{fu.assignedVet}</span>
                      <span className="font-medium text-forest tabular-nums">
                        {formatDate(fu.scheduledDate)} · {formatRelativeDays(fu.scheduledDate)}
                      </span>
                    </div>
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>

        {/* Recent Alerts */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <div>
              <CardTitle>Recent Alerts</CardTitle>
              <CardDescription>Source-labelled operational reminders.</CardDescription>
            </div>
            <Link
              href="/alerts"
              className="text-xs font-medium text-forest hover:underline"
            >
              Manage
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {scopedAlerts.slice(0, 4).map((al) => (
              <Link
                key={al.id}
                href="/alerts"
                className="block rounded-lg border border-border/80 p-3 hover:border-sage transition-colors space-y-1.5"
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <SeverityBadge severity={al.severity} />
                  <EvidenceSourceBadge source={al.evidenceSource} />
                </div>
                <p className="text-xs font-semibold text-charcoal leading-snug">
                  {al.title}
                </p>
                <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                  <span className="truncate">{getFarmById(al.farmId)?.name ?? al.farmId}</span>
                  <span className="shrink-0 ml-2">{formatRelativeDays(al.createdAt)}</span>
                </div>
              </Link>
            ))}
          </CardContent>
        </Card>

        {/* Activity Timeline */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <div>
              <CardTitle>Recent Activity Timeline</CardTitle>
              <CardDescription>Latest farm, vet & demo events.</CardDescription>
            </div>
            <Link
              href="/reports"
              className="text-xs font-medium text-forest hover:underline"
            >
              Reports
            </Link>
          </CardHeader>
          <CardContent>
            <ol className="relative border-l border-border ml-2 space-y-4">
              {scopedActivities.slice(0, 5).map((act) => (
                <li key={act.id} className="ml-4 space-y-1">
                  <span className="absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-forest" />
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-xs font-medium text-charcoal leading-snug">
                      {act.title}
                    </p>
                    <span className="text-[10px] text-muted-foreground shrink-0">
                      {formatRelativeDays(act.timestamp)}
                    </span>
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-snug">
                    {act.detail}
                  </p>
                  <div className="pt-0.5">
                    <EvidenceSourceBadge source={act.evidenceSource} />
                  </div>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      </div>

      {/* Quick Module Access Strip */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            title: "Smart Shed (Phase 2 Demo)",
            desc: "Simulated camera windows & behaviour summaries.",
            href: "/smart-shed",
            icon: ShieldCheck,
          },
          {
            title: "Male CalfCare Adoption",
            desc: "Non-commercial care records & adoption workflow.",
            href: "/calfcare",
            icon: HeartPulse,
          },
          {
            title: "Milk Batch Traceability",
            desc: "QR preview & pooled batch disclosures.",
            href: "/traceability",
            icon: QrCode,
          },
          {
            title: "Cooperative Reports",
            desc: "Print-friendly summaries & CSV exports.",
            href: "/reports",
            icon: PawPrint,
          },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              className="flex items-center gap-3 rounded-xl border border-border bg-white p-4 hover:border-sage hover:shadow-xs transition-all group"
            >
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-sage-soft text-forest">
                <Icon className="h-4 w-4" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-xs font-semibold text-charcoal group-hover:text-forest transition-colors">
                  {item.title}
                </p>
                <p className="text-[11px] text-muted-foreground truncate">
                  {item.desc}
                </p>
              </div>
              <ArrowRight className="h-4 w-4 shrink-0 text-muted-foreground group-hover:text-forest group-hover:translate-x-0.5 transition-all" />
            </Link>
          );
        })}
      </div>

      <AddAnimalDialog open={addAnimalOpen} onOpenChange={setAddAnimalOpen} />
    </div>
  );
}
