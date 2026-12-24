"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  Camera,
  Utensils,
  Droplets,
  BedDouble,
  Footprints,
  Link2,
  Eye,
  EyeOff,
  Cpu,
} from "lucide-react";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { PageHeader } from "@/components/shared/page-header";
import { EthicalNotice } from "@/components/shared/ethical-notice";
import { StatCard } from "@/components/shared/stat-card";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EvidenceSourceBadge } from "@/components/shared/status-badge";
import { SimulatedCameraFeed } from "@/components/smart-shed/simulated-camera-feed";
import { BehaviorBudgetChart } from "@/components/smart-shed/shed-charts";
import { formatDateTime, formatDurationHours } from "@/lib/utils";

export default function SmartShedPage() {
  const { shedCameras, behaviorObservations, getFarmById, getAnimalById } =
    useVeriHerd();

  const [selectedCameraId, setSelectedCameraId] = useState(
    shedCameras[0]?.id ?? "CAM-01"
  );
  const [showOverlays, setShowOverlays] = useState(true);

  const selectedCamera =
    shedCameras.find((c) => c.id === selectedCameraId) ?? shedCameras[0];

  const cameraObservations = useMemo(
    () => behaviorObservations.filter((o) => o.cameraId === selectedCamera.id),
    [behaviorObservations, selectedCamera.id]
  );

  // Aggregate summary metrics across camera's observations
  const totals = useMemo(() => {
    const count = cameraObservations.length || 1;
    return {
      avgFeedingMin: Math.round(
        cameraObservations.reduce((s, o) => s + o.feedingMinutes, 0) / count
      ),
      avgDrinking: (
        cameraObservations.reduce((s, o) => s + o.drinkingEvents, 0) / count
      ).toFixed(1),
      avgLyingMin: Math.round(
        cameraObservations.reduce((s, o) => s + o.lyingMinutes, 0) / count
      ),
      avgStandingMin: Math.round(
        cameraObservations.reduce((s, o) => s + o.standingMinutes, 0) / count
      ),
    };
  }, [cameraObservations]);

  const chartData = useMemo(
    () =>
      cameraObservations.map((o) => {
        const animal = o.animalId ? getAnimalById(o.animalId) : null;
        return {
          label: animal ? animal.name : o.id,
          feedingHrs: Number((o.feedingMinutes / 60).toFixed(2)),
          lyingHrs: Number((o.lyingMinutes / 60).toFixed(2)),
          standingHrs: Number((o.standingMinutes / 60).toFixed(2)),
        };
      }),
    [cameraObservations, getAnimalById]
  );

  return (
    <div className="space-y-5">
      <PageHeader
        title="Smart Shed (Phase 2 Preview)"
        description="CCTV-based behavioural time-budget monitoring interface prepared for future external Smart Shed service integration."
        badge={
          <Badge variant="warning" className="border-dashed">
            <Cpu className="h-3 w-3" />
            Simulated Prototype — No Live Cameras
          </Badge>
        }
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => setShowOverlays((v) => !v)}
          >
            {showOverlays ? (
              <>
                <EyeOff className="h-3.5 w-3.5" />
                Hide Zone Overlays
              </>
            ) : (
              <>
                <Eye className="h-3.5 w-3.5" />
                Show Zone Overlays
              </>
            )}
          </Button>
        }
      />

      <EthicalNotice tone="amber" title="Important Scope & Ethical Disclaimer">
        No physical CCTV cameras, YOLO detectors, or IoT sensors are connected in this software prototype. All camera views and metrics below are clearly labelled simulated placeholders. Behavioural camera observations alone cannot establish reproductive health, diagnose illness, or prove overall animal welfare.
      </EthicalNotice>

      {/* Camera Selection & Simulated Viewport */}
      <div className="grid gap-4 lg:grid-cols-3">
        {/* Camera Selector List */}
        <Card className="flex flex-col">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2">
              <Camera className="h-4 w-4 text-forest" />
              Camera Overview ({shedCameras.length})
            </CardTitle>
            <CardDescription>
              Select a shed camera slot to inspect simulated summaries.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {shedCameras.map((cam) => {
              const farm = getFarmById(cam.farmId);
              const active = cam.id === selectedCamera.id;
              return (
                <button
                  key={cam.id}
                  type="button"
                  onClick={() => setSelectedCameraId(cam.id)}
                  className={`w-full rounded-lg border p-3 text-left transition-all cursor-pointer ${
                    active
                      ? "border-forest bg-sage-soft/60 ring-1 ring-forest/20"
                      : "border-border bg-white hover:border-sage"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-forest">
                      {cam.id}
                    </span>
                    <Badge
                      variant={
                        cam.status === "Simulated Feed" ? "warning" : "neutral"
                      }
                    >
                      {cam.status}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs font-semibold text-charcoal">
                    {cam.name}
                  </p>
                  <p className="text-[11px] text-muted-foreground mt-0.5 truncate">
                    {farm?.name} · {cam.monitoredAnimalIds.length} animals mapped
                  </p>
                </button>
              );
            })}
          </CardContent>
        </Card>

        {/* Camera Viewport */}
        <Card className="lg:col-span-2">
          <CardHeader className="pb-3 flex flex-row flex-wrap items-start justify-between gap-2">
            <div>
              <CardTitle>{selectedCamera.name}</CardTitle>
              <CardDescription>{selectedCamera.location}</CardDescription>
            </div>
            <Badge
              variant={
                selectedCamera.status === "Simulated Feed" ? "warning" : "neutral"
              }
            >
              {selectedCamera.status}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-3">
            <SimulatedCameraFeed
              camera={selectedCamera}
              showOverlays={showOverlays}
            />
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
              <div className="flex flex-wrap items-center gap-2">
                <span>Monitoring labels legend:</span>
                <EvidenceSourceBadge source="Simulated" />
                <EvidenceSourceBadge source="Manually recorded" />
                <EvidenceSourceBadge source="Camera observed" />
                <EvidenceSourceBadge source="Verified" />
              </div>
              <span className="font-mono text-[11px]">
                {selectedCamera.fpsPlaceholder}
              </span>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Behaviour Summary KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Avg. Feeding Duration"
          value={
            cameraObservations.length
              ? formatDurationHours(totals.avgFeedingMin)
              : "Not Recorded"
          }
          helper="Per 6h simulated observation window"
          icon={Utensils}
        />
        <StatCard
          label="Avg. Drinking Visits"
          value={cameraObservations.length ? `${totals.avgDrinking} visits` : "Not Recorded"}
          helper="Trough approach count (demo)"
          icon={Droplets}
        />
        <StatCard
          label="Avg. Lying Duration"
          value={
            cameraObservations.length
              ? formatDurationHours(totals.avgLyingMin)
              : "Not Recorded"
          }
          helper="Resting comfort context (demo)"
          icon={BedDouble}
        />
        <StatCard
          label="Avg. Standing Duration"
          value={
            cameraObservations.length
              ? formatDurationHours(totals.avgStandingMin)
              : "Not Recorded"
          }
          helper={
            selectedCamera.tetheringVisible
              ? "Tethering visible in camera zone"
              : "Tethering not visible in camera zone"
          }
          icon={Footprints}
        />
      </div>

      {/* Charts + Tethering Summary */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle>Daily Activity Time-Budget Summary</CardTitle>
            <CardDescription>
              Simulated 6-hour window distribution per mapped animal ({selectedCamera.id}).
            </CardDescription>
          </CardHeader>
          <CardContent>
            {chartData.length > 0 ? (
              <BehaviorBudgetChart data={chartData} />
            ) : (
              <div className="py-12 text-center text-xs text-muted-foreground">
                No camera observations ingested for {selectedCamera.id} yet (camera not connected).
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <CardTitle>Phase 2 Integration Contract</CardTitle>
            <CardDescription>
              Architectural boundary documented in the repository.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="rounded-lg border border-border bg-[#FAFAF6] p-3 space-y-1">
              <p className="font-semibold text-charcoal flex items-center gap-1.5">
                <Link2 className="h-3.5 w-3.5 text-forest" />
                Planned Ingestion Endpoint
              </p>
              <code className="block rounded bg-white border border-border px-2 py-1 text-[10px] text-forest break-all">
                POST /api/v1/integrations/smart-shed/observations
              </code>
            </div>
            <ul className="space-y-1.5 text-[11px] text-muted-foreground list-disc pl-4 leading-relaxed">
              <li>Receives aggregated time-budgets only — never raw video streams.</li>
              <li>Requires signed service auth, idempotency key, and UTC window bounds.</li>
              <li>Pipeline quality score is tracked separately from welfare scores.</li>
            </ul>
            <div className="border-t border-border pt-2.5 flex items-center justify-between text-[11px]">
              <span className="text-muted-foreground">Mapped Animals</span>
              <span className="font-semibold text-charcoal">
                {selectedCamera.monitoredAnimalIds.length}
              </span>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Behaviour Event Timeline */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle>Behaviour Observation Timeline</CardTitle>
          <CardDescription>
            Every record explicitly identifies its provenance and tethering visibility.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {cameraObservations.length === 0 ? (
            <p className="text-xs text-muted-foreground py-4">
              Not Recorded — no observations available for {selectedCamera.id}.
            </p>
          ) : (
            cameraObservations.map((obs) => {
              const animal = obs.animalId ? getAnimalById(obs.animalId) : null;
              return (
                <div
                  key={obs.id}
                  className="rounded-lg border border-border p-4 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-forest">
                        {obs.id}
                      </span>
                      {animal && (
                        <Link
                          href={`/animals/${animal.id}`}
                          className="text-xs font-semibold text-charcoal hover:text-forest hover:underline"
                        >
                          {animal.name} ({animal.id})
                        </Link>
                      )}
                      <EvidenceSourceBadge source={obs.evidenceSource} />
                      <Badge
                        variant={
                          obs.tetheringObserved === "Loose / Untethered"
                            ? "success"
                            : obs.tetheringObserved === "Not Visible"
                            ? "outline"
                            : "warning"
                        }
                      >
                        Tether: {obs.tetheringObserved}
                      </Badge>
                    </div>
                    <span className="text-[11px] text-muted-foreground tabular-nums">
                      {formatDateTime(obs.windowStart)} – {formatDateTime(obs.windowEnd)}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">{obs.notes}</p>
                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-1 text-[11px]">
                    <div className="rounded bg-[#FAFAF6] px-2.5 py-1.5 border border-border/60">
                      <span className="text-muted-foreground block">Feeding</span>
                      <span className="font-semibold text-charcoal">
                        {formatDurationHours(obs.feedingMinutes)}
                      </span>
                    </div>
                    <div className="rounded bg-[#FAFAF6] px-2.5 py-1.5 border border-border/60">
                      <span className="text-muted-foreground block">Drinking</span>
                      <span className="font-semibold text-charcoal">
                        {obs.drinkingEvents} visits
                      </span>
                    </div>
                    <div className="rounded bg-[#FAFAF6] px-2.5 py-1.5 border border-border/60">
                      <span className="text-muted-foreground block">Lying</span>
                      <span className="font-semibold text-charcoal">
                        {formatDurationHours(obs.lyingMinutes)}
                      </span>
                    </div>
                    <div className="rounded bg-[#FAFAF6] px-2.5 py-1.5 border border-border/60">
                      <span className="text-muted-foreground block">Standing</span>
                      <span className="font-semibold text-charcoal">
                        {formatDurationHours(obs.standingMinutes)}
                      </span>
                    </div>
                    <div className="rounded bg-[#FAFAF6] px-2.5 py-1.5 border border-border/60">
                      <span className="text-muted-foreground block">Data Quality</span>
                      <span className="font-semibold text-forest tabular-nums">
                        {Math.round(obs.qualityScore * 100)}%
                      </span>
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </CardContent>
      </Card>
    </div>
  );
}
