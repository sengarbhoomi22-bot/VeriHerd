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

export default function ReportsPage() {
  const { selectedFarmId } = useAuth();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [animals, setAnimals] = useState<AnimalResponse[]>([]);
  const [tiers, setTiers] = useState<WelfareTierResponse[]>([]);
  const [cases, setCases] = useState<RecoveryCaseResponse[]>([]);
  const [calves, setCalves] = useState<CalfResponse[]>([]);

  const loadReports = useCallback(async (signal?: AbortSignal) => {
    if (!selectedFarmId) return;
    setLoading(true);
    setError(null);
    try {
      const [aRes, tRes, cRes, calfRes] = await Promise.all([
        vatasaraApi.animals.listForFarm(selectedFarmId, { limit: 200, offset: 0 }, signal),
        vatasaraApi.welfare.listFarmTiers(selectedFarmId, { limit: 50, offset: 0 }, signal),
        vatasaraApi.recovery.listFarmCases(selectedFarmId, { limit: 100, offset: 0 }, signal),
        vatasaraApi.calfcare.listFarmCalves(selectedFarmId, { limit: 100, offset: 0 }, signal),
      ]);
      if (signal?.aborted) return;
      setAnimals(aRes.items);
      setTiers(tRes.items);
      setCases(cRes.items);
      setCalves(calfRes.items);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setError(err instanceof ApiError ? err.detail : "Failed to load farm reports.");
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
  if (loading && animals.length === 0) return <LoadingState label="Generating farm reports from backend..." />;

  const speciesCounts = Object.entries(
    animals.reduce<Record<string, number>>((acc, a) => {
      const k = `${a.species} (${a.sex})`;
      acc[k] = (acc[k] ?? 0) + 1;
      return acc;
    }, {})
  ).map(([label, count]) => ({ label, count }));

  const caseStatusCounts = Object.entries(
    cases.reduce<Record<string, number>>((acc, c) => {
      acc[c.status] = (acc[c.status] ?? 0) + 1;
      return acc;
    }, {})
  ).map(([label, count]) => ({ label, count }));

  return (
    <div className="space-y-4">
      {error && <ErrorState message={error} onRetry={() => void loadReports()} />}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card className="border-border bg-white">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Herd Composition (Live Backend Counts)</CardTitle>
          </CardHeader>
          <CardContent className="h-56 text-xs">
            {speciesCounts.length === 0 ? (
              <p className="text-muted-foreground">No animal records available yet.</p>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={speciesCounts}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#2d6a4f" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card className="border-border bg-white">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Recovery Cases by Status</CardTitle>
          </CardHeader>
          <CardContent className="h-56 text-xs">
            {caseStatusCounts.length === 0 ? (
              <p className="text-muted-foreground">No recovery cases recorded yet.</p>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={caseStatusCounts}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#40916c" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="border-border bg-white">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm flex items-center gap-2">
            <FileBarChart2 className="h-4 w-4 text-forest" />
            Farm Operational Exports (CSV)
          </CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
          <div className="rounded border border-border p-3 space-y-2">
            <p className="font-semibold">Animal Registry ({animals.length})</p>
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
              <Download className="h-3.5 w-3.5 mr-1" /> Export CSV
            </Button>
          </div>
          <div className="rounded border border-border p-3 space-y-2">
            <p className="font-semibold">Welfare Tiers ({tiers.length})</p>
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
              <Download className="h-3.5 w-3.5 mr-1" /> Export CSV
            </Button>
          </div>
          <div className="rounded border border-border p-3 space-y-2">
            <p className="font-semibold">Recovery Cases ({cases.length})</p>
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
              <Download className="h-3.5 w-3.5 mr-1" /> Export CSV
            </Button>
          </div>
          <div className="rounded border border-border p-3 space-y-2">
            <p className="font-semibold">Calves ({calves.length})</p>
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
              <Download className="h-3.5 w-3.5 mr-1" /> Export CSV
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
