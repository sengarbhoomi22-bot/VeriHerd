"use client";

import React, { useMemo, useState } from "react";
import {
  HeartPulse,
  Baby,
  Utensils,
  Home,
  AlertCircle,
  CheckCircle2,
  HelpCircle,
  ShieldCheck,
} from "lucide-react";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { PageHeader } from "@/components/shared/page-header";
import { EthicalNotice } from "@/components/shared/ethical-notice";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  EvidenceSourceBadge,
  VerificationBadge,
  WelfareTierBadge,
} from "@/components/shared/status-badge";
import { WelfarePrinciplesTrendChart } from "@/components/welfare/welfare-charts";
import { formatDate } from "@/lib/utils";
import type { WelfarePrincipleKey } from "@/types";

const PRINCIPLE_META: Array<{
  key: WelfarePrincipleKey;
  title: string;
  subtitle: string;
  icon: typeof HeartPulse;
}> = [
  {
    key: "reproductive_health",
    title: "Reproductive Health",
    subtitle: "Prompt reporting, vet engagement & recovery completion.",
    icon: HeartPulse,
  },
  {
    key: "calf_care",
    title: "Calf Care",
    subtitle: "Colostrum logs & responsible non-commercial male calf care.",
    icon: Baby,
  },
  {
    key: "feeding",
    title: "Feeding",
    subtitle: "Clean water access, fodder balance & mineral observations.",
    icon: Utensils,
  },
  {
    key: "housing_comfort",
    title: "Housing & Comfort",
    subtitle: "Resting surface, thermal shade & tether-free duration.",
    icon: Home,
  },
];

export default function WelfarePage() {
  const { farms, welfareAssessments } = useVeriHerd();
  const [selectedFarmId, setSelectedFarmId] = useState(farms[0]?.id ?? "farm-01");
  const [principleFilter, setPrincipleFilter] = useState<string>("all");

  const farm = farms.find((f) => f.id === selectedFarmId) ?? farms[0];
  const assessment =
    welfareAssessments.find((w) => w.farmId === farm.id) ?? welfareAssessments[0];

  const verifiedCount = assessment.indicators.filter(
    (i) => i.verificationStatus === "Verified"
  ).length;
  const totalIndicators = assessment.indicators.length;

  const filteredIndicators = useMemo(
    () =>
      principleFilter === "all"
        ? assessment.indicators
        : assessment.indicators.filter((i) => i.principle === principleFilter),
    [assessment.indicators, principleFilter]
  );

  return (
    <div className="space-y-5">
      <PageHeader
        title="Explainable Welfare Assessment"
        description="Transparent, evidence-grounded breakdown across VeriHerd's four dairy welfare principles. Confidence is intentionally separated from welfare scores."
        badge={<Badge variant="warning">Provisional Demo Scores</Badge>}
        actions={
          <select
            aria-label="Select farm for welfare assessment"
            value={selectedFarmId}
            onChange={(e) => {
              setSelectedFarmId(e.target.value);
              setPrincipleFilter("all");
            }}
            className="h-9 rounded-md border border-input bg-white px-3 text-xs font-medium text-charcoal focus:border-primary focus:outline-none"
          >
            {farms.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name} ({f.district})
              </option>
            ))}
          </select>
        }
      />

      <EthicalNotice title="Scoring Philosophy — Do Not Punish Sick Animals">
        These are provisional demo indicators; the final explainable rule engine is not yet implemented. Farms are evaluated on how promptly they detect, report, engage veterinarians, and complete recovery — never simply on whether an animal becomes ill. Missing information lowers <span className="font-semibold">data coverage & confidence</span> and is never interpreted as cruelty.
      </EthicalNotice>

      {/* Score Summary Strip: Separate Welfare Score vs Confidence Coverage */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="border-forest/25 bg-[#10392E] text-white">
          <CardHeader className="pb-2">
            <CardDescription className="text-[#C6D5BE]">
              Overall Provisional Welfare Score · {assessment.assessmentPeriod}
            </CardDescription>
            <div className="flex items-baseline gap-2 pt-1">
              <span className="text-4xl font-semibold tracking-tight tabular-nums">
                {assessment.overallProvisionalScore}
              </span>
              <span className="text-sm text-[#A8B9A0]">/ 100 (provisional)</span>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <Badge className="bg-white/15 text-white border-white/20 hover:bg-white/15">
                <ShieldCheck className="h-3 w-3 text-[#C6D5BE]" />
                {assessment.welfareTier}
              </Badge>
            </div>
            <p className="text-[11px] text-white/75 leading-relaxed">
              Farm: {farm.name} ({farm.village}, {farm.district}) · Shed: {farm.shedType}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Data Coverage & Confidence (Separate Metric)</CardDescription>
            <div className="flex items-baseline justify-between gap-2 pt-1">
              <span className="text-3xl font-semibold text-charcoal tabular-nums">
                {assessment.dataCoveragePercent}%
              </span>
              <Badge
                variant={
                  assessment.confidenceLevel === "High"
                    ? "success"
                    : assessment.confidenceLevel === "Moderate"
                    ? "warning"
                    : "neutral"
                }
              >
                {assessment.confidenceLevel} Confidence
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-2.5">
            <div className="h-2 rounded-full bg-muted overflow-hidden">
              <div
                className="h-full rounded-full bg-forest"
                style={{ width: `${assessment.dataCoveragePercent}%` }}
              />
            </div>
            <p className="text-[11px] text-muted-foreground leading-relaxed">
              {assessment.confidenceRationale}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Evidence Verification Split</CardDescription>
            <CardTitle className="text-lg pt-1 tabular-nums">
              {verifiedCount} of {totalIndicators} indicators verified
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="inline-flex items-center gap-1.5 text-forest">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Verified (Vet / Inspector)
              </span>
              <span className="font-semibold tabular-nums">{verifiedCount}</span>
            </div>
            <div className="flex items-center justify-between text-xs">
              <span className="inline-flex items-center gap-1.5 text-amber-muted">
                <AlertCircle className="h-3.5 w-3.5" />
                Pending / Unverified
              </span>
              <span className="font-semibold tabular-nums">
                {
                  assessment.indicators.filter(
                    (i) =>
                      i.verificationStatus === "Pending Review" ||
                      i.verificationStatus === "Unverified" ||
                      i.verificationStatus === "Not Verified"
                  ).length
                }
              </span>
            </div>
            <div className="flex items-center justify-between text-xs">
              <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                <HelpCircle className="h-3.5 w-3.5" />
                Not Recorded
              </span>
              <span className="font-semibold tabular-nums">
                {
                  assessment.indicators.filter(
                    (i) => i.verificationStatus === "Not Recorded"
                  ).length
                }
              </span>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* 4 Main Welfare Principle Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {PRINCIPLE_META.map((p) => {
          const Icon = p.icon;
          const score = assessment.principleScores[p.key];
          const isSelected = principleFilter === p.key;
          return (
            <button
              key={p.key}
              type="button"
              onClick={() =>
                setPrincipleFilter((prev) => (prev === p.key ? "all" : p.key))
              }
              className={`rounded-xl border p-5 text-left transition-all cursor-pointer ${
                isSelected
                  ? "border-forest bg-sage-soft/50 ring-1 ring-forest/25"
                  : "border-border bg-white hover:border-sage"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sage-soft text-forest">
                  <Icon className="h-4 w-4" />
                </div>
                <span className="text-xl font-semibold text-charcoal tabular-nums">
                  {score !== null ? score : "—"}
                  {score !== null && (
                    <span className="text-[11px] font-normal text-muted-foreground">
                      /100
                    </span>
                  )}
                </span>
              </div>
              <h3 className="mt-3 text-sm font-semibold text-charcoal">{p.title}</h3>
              <p className="mt-1 text-[11px] text-muted-foreground leading-relaxed">
                {p.subtitle}
              </p>
              <div className="mt-3">
                {score !== null ? (
                  <div className="h-1.5 rounded-full bg-muted overflow-hidden">
                    <div
                      className="h-full rounded-full bg-forest"
                      style={{ width: `${score}%` }}
                    />
                  </div>
                ) : (
                  <Badge variant="outline" className="border-dashed text-muted-foreground">
                    Not Recorded
                  </Badge>
                )}
              </div>
            </button>
          );
        })}
      </div>

      {/* Indicator Breakdown & Missing Information */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2 pb-3">
            <div>
              <CardTitle>
                Indicator Breakdown ({filteredIndicators.length})
              </CardTitle>
              <CardDescription>
                Shows why each indicator holds its current status and evidence provenance.
              </CardDescription>
            </div>
            {principleFilter !== "all" && (
              <button
                type="button"
                onClick={() => setPrincipleFilter("all")}
                className="text-xs font-medium text-forest hover:underline cursor-pointer"
              >
                Show all principles
              </button>
            )}
          </CardHeader>
          <CardContent className="space-y-3">
            {filteredIndicators.map((ind) => (
              <div
                key={ind.id}
                className="rounded-lg border border-border p-4 space-y-2"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-[10px] font-semibold text-muted-foreground bg-muted px-1.5 py-0.5 rounded">
                        {ind.code}
                      </span>
                      <span className="text-xs font-semibold text-charcoal">
                        {ind.name}
                      </span>
                    </div>
                    <p className="text-[11px] text-muted-foreground mt-0.5">
                      {ind.description}
                    </p>
                  </div>
                  <div className="text-right shrink-0">
                    <span className="text-sm font-semibold text-forest tabular-nums block">
                      {ind.provisionalScore !== null
                        ? `${ind.provisionalScore}/${ind.maxScore}`
                        : "Not Recorded"}
                    </span>
                    <Badge
                      variant={
                        ind.status === "Strong"
                          ? "success"
                          : ind.status === "Adequate"
                          ? "info"
                          : ind.status === "Needs Attention"
                          ? "warning"
                          : "outline"
                      }
                    >
                      {ind.status}
                    </Badge>
                  </div>
                </div>
                <div className="rounded-md bg-[#FAFAF6] border border-border/60 px-3 py-2 text-xs text-charcoal/90 leading-relaxed">
                  <span className="font-medium text-forest">Why this status: </span>
                  {ind.rationale}
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <VerificationBadge status={ind.verificationStatus} />
                    <EvidenceSourceBadge source={ind.evidenceSource} />
                  </div>
                  <span className="text-[10px] text-muted-foreground tabular-nums">
                    {ind.linkedRecordCount} linked record
                    {ind.linkedRecordCount === 1 ? "" : "s"} · Updated{" "}
                    {formatDate(ind.lastUpdated)}
                  </span>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle>Missing Information</CardTitle>
              <CardDescription>
                Transparent gaps — never assumed to indicate neglect.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {assessment.missingInformation.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No missing indicator records for this farm.
                </p>
              ) : (
                assessment.missingInformation.map((item, idx) => (
                  <div
                    key={idx}
                    className="flex items-start gap-2 rounded-lg border border-dashed border-border bg-[#FAFAF6] p-3 text-xs text-charcoal"
                  >
                    <HelpCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                    <span className="leading-relaxed">{item}</span>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle>Farm Welfare Tier Summary</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {farms.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setSelectedFarmId(f.id)}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-xs transition-colors cursor-pointer ${
                    f.id === farm.id
                      ? "border-forest bg-sage-soft/50"
                      : "border-border hover:bg-muted/60"
                  }`}
                >
                  <div className="min-w-0">
                    <p className="font-medium text-charcoal truncate">{f.name}</p>
                    <p className="text-[10px] text-muted-foreground tabular-nums">
                      Score {f.provisionalWelfareScore} · Cov. {f.dataCoveragePercent}%
                    </p>
                  </div>
                  <WelfareTierBadge tier={f.welfareTier} />
                </button>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Historical Trend */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle>Historical Provisional Trend — {farm.name}</CardTitle>
          <CardDescription>
            Six-month demo comparison across all four welfare principles.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <WelfarePrinciplesTrendChart data={assessment.monthlyTrend} />
        </CardContent>
      </Card>
    </div>
  );
}
