"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, FileBarChart2 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { exportToCsv } from "@/lib/csv";
import { vatasaraApi } from "@/services/vatasara-api";
import type {
  AnimalResponse,
  CalfResponse,
  RecoveryCaseResponse,
  WelfareTierResponse,
} from "@/types/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  EmptyFarmState,
  ErrorState,
  LoadingState,
} from "@/components/shared/state-views";
import { formatNumber, useLanguage, useTranslations } from "@/i18n";

const REPORT_ANIMAL_PAGE_SIZE = 100;

type ReportFailure =
  | { kind: "api"; detail: string }
  | { kind: "partialAnimals"; count: number }
  | { kind: "animals" | "tiers" | "cases" | "calves" };

export default function ReportsPage() {
  const t = useTranslations();
  const { language } = useLanguage();
  const { selectedFarmId } = useAuth();
  const [loading, setLoading] = useState(false);
  const [failures, setFailures] = useState<ReportFailure[]>([]);
  const [animals, setAnimals] = useState<AnimalResponse[]>([]);
  const [tiers, setTiers] = useState<WelfareTierResponse[]>([]);
  const [cases, setCases] = useState<RecoveryCaseResponse[]>([]);
  const [calves, setCalves] = useState<CalfResponse[]>([]);

  const formatSpecies = (species: AnimalResponse["species"]) => {
    switch (species) {
      case "cow":
        return t.reports.speciesCow;
      case "buffalo":
        return t.reports.speciesBuffalo;
      default:
        return species;
    }
  };

  const formatSex = (sex: AnimalResponse["sex"]) => {
    switch (sex) {
      case "female":
        return t.reports.sexFemale;
      case "male":
        return t.reports.sexMale;
      case "unknown":
        return t.reports.sexUnknown;
      default:
        return sex;
    }
  };

  const formatCaseStatus = (status: RecoveryCaseResponse["status"]) => {
    switch (status) {
      case "planned":
        return t.reports.caseStatusPlanned;
      case "completed":
        return t.reports.caseStatusCompleted;
      case "overdue":
        return t.reports.caseStatusOverdue;
      case "not_verified":
        return t.reports.caseStatusNotVerified;
      default:
        return String(status).replace(/_/g, " ");
    }
  };

  const error =
    failures.length > 0
      ? failures
          .map((failure) => {
            switch (failure.kind) {
              case "api":
                return failure.detail;
              case "partialAnimals":
                return `${t.reports.partialAnimalsPrefix} ${formatNumber(
                  failure.count,
                  language
                )} ${
                  failure.count === 1
                    ? t.reports.partialAnimalsSingular
                    : t.reports.partialAnimalsPlural
                }`;
              case "animals":
                return t.reports.failedToLoadAnimals;
              case "tiers":
                return t.reports.failedToLoadTiers;
              case "cases":
                return t.reports.failedToLoadCases;
              case "calves":
                return t.reports.failedToLoadCalves;
            }
          })
          .join(" ")
      : null;

  const loadReports = useCallback(async (signal?: AbortSignal) => {
    if (!selectedFarmId) return;
    setLoading(true);
    setFailures([]);

    const loadLatestAnimals = async () => {
      const latestAnimals: AnimalResponse[] = [];
      let offset = 0;
      let total = 0;
      let partialError: unknown = null;

      do {
        try {
          const page = await vatasaraApi.animals.listForFarm(
            selectedFarmId,
            { limit: REPORT_ANIMAL_PAGE_SIZE, offset },
            signal
          );
          if (signal?.aborted) return { items: latestAnimals, partialError: null };

          latestAnimals.push(...page.items);
          total = page.total;
          offset += page.items.length;
        } catch (err) {
          if (err instanceof DOMException && err.name === "AbortError") {
            return { items: latestAnimals, partialError: null };
          }
          partialError = err;
          break;
        }
      } while (offset < total && offset > 0);

      return { items: latestAnimals, partialError };
    };

    try {
      const [animalResult, tierResult, caseResult, calfResult] = await Promise.allSettled([
        loadLatestAnimals(),
        vatasaraApi.welfare.listFarmTiers(selectedFarmId, { limit: 50, offset: 0 }, signal),
        vatasaraApi.recovery.listFarmCases(selectedFarmId, { limit: 100, offset: 0 }, signal),
        vatasaraApi.calfcare.listFarmCalves(selectedFarmId, { limit: 100, offset: 0 }, signal),
      ]);
      if (signal?.aborted) return;

      const nextFailures: ReportFailure[] = [];

      if (animalResult.status === "fulfilled") {
        setAnimals(animalResult.value.items);
        if (animalResult.value.partialError) {
          nextFailures.push({
            kind: "partialAnimals",
            count: animalResult.value.items.length,
          });
        }
      } else {
        nextFailures.push(
          animalResult.reason instanceof ApiError
            ? { kind: "api", detail: animalResult.reason.detail }
            : { kind: "animals" }
        );
      }

      if (tierResult.status === "fulfilled") {
        setTiers(tierResult.value.items);
      } else {
        nextFailures.push(
          tierResult.reason instanceof ApiError
            ? { kind: "api", detail: tierResult.reason.detail }
            : { kind: "tiers" }
        );
      }

      if (caseResult.status === "fulfilled") {
        setCases(caseResult.value.items);
      } else {
        nextFailures.push(
          caseResult.reason instanceof ApiError
            ? { kind: "api", detail: caseResult.reason.detail }
            : { kind: "cases" }
        );
      }

      if (calfResult.status === "fulfilled") {
        setCalves(calfResult.value.items);
      } else {
        nextFailures.push(
          calfResult.reason instanceof ApiError
            ? { kind: "api", detail: calfResult.reason.detail }
            : { kind: "calves" }
        );
      }

      setFailures(nextFailures);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [selectedFarmId]);

  useEffect(() => {
    const ac = new AbortController();
    void loadReports(ac.signal);
    return () => ac.abort();
  }, [loadReports]);

  if (!selectedFarmId) return <EmptyFarmState />;
  if (loading && animals.length === 0) {
    return <LoadingState label={t.reports.loadingLabel} />;
  }

  const speciesCounts = Object.entries(
    animals.reduce<Record<string, number>>((acc, a) => {
      const k = `${formatSpecies(a.species)} (${formatSex(a.sex)})`;
      acc[k] = (acc[k] ?? 0) + 1;
      return acc;
    }, {})
  ).map(([label, count]) => ({ label, count }));

  const caseStatusCounts = Object.entries(
    cases.reduce<Record<string, number>>((acc, c) => {
      const k = formatCaseStatus(c.status);
      acc[k] = (acc[k] ?? 0) + 1;
      return acc;
    }, {})
  ).map(([label, count]) => ({ label, count }));

  return (
    <div className="space-y-4">
      {error && <ErrorState message={error} onRetry={() => void loadReports()} />}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card className="border-border bg-white">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">
              {t.reports.herdCompositionTitle}
            </CardTitle>
          </CardHeader>
          <CardContent className="h-56 text-xs">
            {speciesCounts.length === 0 ? (
              <p className="text-muted-foreground">{t.reports.noAnimalsYet}</p>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={speciesCounts}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fontSize: 11 }}
                    tickFormatter={(value) => formatNumber(Number(value), language)}
                  />
                  <Tooltip
                    formatter={(value) => [
                      formatNumber(Number(value), language),
                      t.reports.countLabel,
                    ]}
                  />
                  <Bar
                    dataKey="count"
                    name={t.reports.countLabel}
                    fill="#2d6a4f"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card className="border-border bg-white">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">
              {t.reports.recoveryCasesByStatusTitle}
            </CardTitle>
          </CardHeader>
          <CardContent className="h-56 text-xs">
            {caseStatusCounts.length === 0 ? (
              <p className="text-muted-foreground">
                {t.reports.noRecoveryCasesYet}
              </p>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={caseStatusCounts}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fontSize: 11 }}
                    tickFormatter={(value) => formatNumber(Number(value), language)}
                  />
                  <Tooltip
                    formatter={(value) => [
                      formatNumber(Number(value), language),
                      t.reports.countLabel,
                    ]}
                  />
                  <Bar
                    dataKey="count"
                    name={t.reports.countLabel}
                    fill="#40916c"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="border-border bg-white">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm flex items-center gap-2">
            <FileBarChart2 className="h-4 w-4 text-forest" aria-hidden="true" />
            {t.reports.operationalExportsTitle}
          </CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
          <div className="rounded border border-border p-3 space-y-2">
            <p className="font-semibold">
              {t.reports.animalRegistryLabel} ({formatNumber(animals.length, language)})
            </p>
            <Button
              size="sm"
              variant="outline"
              className="w-full h-7 text-xs"
              disabled={animals.length === 0}
              onClick={() =>
                exportToCsv(
                  "vatasara_animals.csv",
                  ["id", "pashu_aadhaar_tag", "display_name", "species", "breed", "sex", "status"],
                  animals.map((a) => [a.id, a.pashu_aadhaar_tag, a.display_name, a.species, a.breed, a.sex, a.status])
                )
              }
            >
              <Download className="h-3.5 w-3.5 mr-1" aria-hidden="true" />{" "}
              {t.reports.exportCsvButton}
            </Button>
          </div>
          <div className="rounded border border-border p-3 space-y-2">
            <p className="font-semibold">
              {t.reports.welfareTiersLabel} ({formatNumber(tiers.length, language)})
            </p>
            <Button
              size="sm"
              variant="outline"
              className="w-full h-7 text-xs"
              disabled={tiers.length === 0}
              onClick={() =>
                exportToCsv(
                  "vatasara_welfare_tiers.csv",
                  ["id", "period_start", "period_end", "tier", "confidence_score", "critical_floor_breached"],
                  tiers.map((t) => [t.id, t.period_start, t.period_end, t.tier, t.confidence_score, String(t.critical_floor_breached)])
                )
              }
            >
              <Download className="h-3.5 w-3.5 mr-1" aria-hidden="true" />{" "}
              {t.reports.exportCsvButton}
            </Button>
          </div>
          <div className="rounded border border-border p-3 space-y-2">
            <p className="font-semibold">
              {t.reports.recoveryCasesLabel} ({formatNumber(cases.length, language)})
            </p>
            <Button
              size="sm"
              variant="outline"
              className="w-full h-7 text-xs"
              disabled={cases.length === 0}
              onClick={() =>
                exportToCsv(
                  "vatasara_recovery_cases.csv",
                  ["id", "animal_id", "status", "opened_at", "due_date"],
                  cases.map((c) => [c.id, c.animal_id, c.status, c.opened_at, c.due_date])
                )
              }
            >
              <Download className="h-3.5 w-3.5 mr-1" aria-hidden="true" />{" "}
              {t.reports.exportCsvButton}
            </Button>
          </div>
          <div className="rounded border border-border p-3 space-y-2">
            <p className="font-semibold">
              {t.reports.calvesLabel} ({formatNumber(calves.length, language)})
            </p>
            <Button
              size="sm"
              variant="outline"
              className="w-full h-7 text-xs"
              disabled={calves.length === 0}
              onClick={() =>
                exportToCsv(
                  "vatasara_calves.csv",
                  ["id", "mother_animal_id", "sex", "born_at", "registration_status"],
                  calves.map((c) => [c.id, c.mother_animal_id, c.sex, c.born_at, c.registration_status])
                )
              }
            >
              <Download className="h-3.5 w-3.5 mr-1" aria-hidden="true" />{" "}
              {t.reports.exportCsvButton}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
