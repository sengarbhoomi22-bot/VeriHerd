"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  HeartHandshake,
  Baby,
  CheckCircle2,
  ClipboardList,
  MapPin,
  ShieldCheck,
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  AdoptionStatusBadge,
  VerificationBadge,
} from "@/components/shared/status-badge";
import { AdoptionDialog } from "@/components/calfcare/adoption-dialog";
import { formatAgeFromMonths, formatDate } from "@/lib/utils";
import { toast } from "sonner";
import type { AdoptionStatus, MaleCalf } from "@/types";

export default function CalfCarePage() {
  const {
    maleCalves,
    adoptionApplications,
    getFarmById,
    getAnimalById,
    updateAdoptionStatus,
  } = useVeriHerd();

  const [applyCalf, setApplyCalf] = useState<MaleCalf | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("all");

  const filteredCalves =
    statusFilter === "all"
      ? maleCalves
      : maleCalves.filter((c) => c.adoptionStatus === statusFilter);

  const activeApplications = adoptionApplications.filter(
    (a) => a.status !== "Adopted"
  );
  const adoptionHistory = adoptionApplications.filter(
    (a) => a.status === "Adopted"
  );

  const advanceStatus = (
    appId: string,
    current: AdoptionStatus
  ) => {
    const order: AdoptionStatus[] = [
      "Application received",
      "Under review",
      "Approved",
      "Adopted",
    ];
    const idx = order.indexOf(current);
    if (idx === -1 || idx >= order.length - 1) return;
    const next = order[idx + 1];
    updateAdoptionStatus(appId, next, `Transitioned to "${next}" via cooperative review.`);
    toast.success(`Application ${appId} moved to ${next}`);
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="CalfCare — Male Calf Welfare & Adoption"
        description="Responsible early-life care milestones and verified non-commercial adoption pathways for male dairy calves."
      />

      <EthicalNotice title="Ethical Care Commitment">
        CalfCare prioritizes animal dignity, timely colostrum feeding, and verified shelter placement — never commercial calf trading or auctioning. Missing records are labelled <span className="font-semibold">Not Recorded</span> until a veterinary visit completes verification.
      </EthicalNotice>

      {/* Summary KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Registered Male Calves"
          value={maleCalves.length}
          helper="Tracked with maternal linkage"
          icon={Baby}
          tone="forest"
        />
        <StatCard
          label="Available for Adoption"
          value={maleCalves.filter((c) => c.adoptionStatus === "Available").length}
          helper="Open for sanctuary & farm care"
          icon={HeartHandshake}
        />
        <StatCard
          label="Active Applications"
          value={activeApplications.length}
          helper="Received, under review, or approved"
          icon={ClipboardList}
          tone="warning"
        />
        <StatCard
          label="Successfully Adopted"
          value={maleCalves.filter((c) => c.adoptionStatus === "Adopted").length}
          helper="With post-adoption check tracking"
          icon={CheckCircle2}
        />
      </div>

      <Tabs defaultValue="calves">
        <TabsList>
          <TabsTrigger value="calves">Calf Profiles ({maleCalves.length})</TabsTrigger>
          <TabsTrigger value="applications">
            Adoption Applications ({activeApplications.length})
          </TabsTrigger>
          <TabsTrigger value="history">
            Adoption History ({adoptionHistory.length})
          </TabsTrigger>
        </TabsList>

        {/* Calf Profiles */}
        <TabsContent value="calves" className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            {(
              [
                "all",
                "Available",
                "Application received",
                "Under review",
                "Approved",
                "Adopted",
              ] as const
            ).map((status) => (
              <button
                key={status}
                type="button"
                onClick={() => setStatusFilter(status)}
                className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                  statusFilter === status
                    ? "border-forest bg-forest text-white"
                    : "border-border bg-white text-charcoal hover:bg-muted"
                }`}
              >
                {status === "all" ? "All Statuses" : status}
              </button>
            ))}
          </div>

          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {filteredCalves.map((calf) => {
              const farm = getFarmById(calf.farmId);
              const dam = calf.damAnimalId ? getAnimalById(calf.damAnimalId) : undefined;
              return (
                <Card key={calf.id} className="flex flex-col">
                  <CardHeader className="pb-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="font-mono text-[10px] font-semibold text-forest">
                          {calf.id} · Tag {calf.earTagId}
                        </span>
                        <CardTitle className="mt-0.5">{calf.name}</CardTitle>
                        <CardDescription>
                          {calf.breed} ({calf.species}) · {formatAgeFromMonths(calf.ageMonths)}
                        </CardDescription>
                      </div>
                      <AdoptionStatusBadge status={calf.adoptionStatus} />
                    </div>
                  </CardHeader>
                  <CardContent className="flex-1 flex flex-col justify-between gap-3 text-xs">
                    <div className="space-y-2.5">
                      <p className="text-charcoal/90 leading-relaxed">
                        {calf.careSummary}
                      </p>
                      <div className="grid grid-cols-2 gap-2 rounded-lg border border-border bg-[#FAFAF6] p-3 text-[11px]">
                        <div>
                          <span className="text-muted-foreground block">Weight</span>
                          <span className="font-medium text-charcoal">
                            {calf.weightKg ? `${calf.weightKg} kg` : "Not Recorded"}
                          </span>
                        </div>
                        <div>
                          <span className="text-muted-foreground block">Colostrum Log</span>
                          <span className="font-medium text-charcoal">
                            {calf.colostrumFedRecorded ? "Recorded" : "Not Recorded"}
                          </span>
                        </div>
                        <div>
                          <span className="text-muted-foreground block">Vaccination</span>
                          <span className="font-medium text-charcoal">
                            {calf.vaccinationStatus}
                          </span>
                        </div>
                        <div>
                          <span className="text-muted-foreground block">Dam</span>
                          {dam ? (
                            <Link
                              href={`/animals/${dam.id}`}
                              className="font-medium text-forest hover:underline"
                            >
                              {dam.name}
                            </Link>
                          ) : (
                            <span>Not Recorded</span>
                          )}
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
                        <span className="inline-flex items-center gap-1 truncate">
                          <MapPin className="h-3 w-3 shrink-0" />
                          {farm?.name}
                        </span>
                        <VerificationBadge status={calf.healthRecordStatus} />
                      </div>
                    </div>

                    <div className="pt-2 border-t border-border/60 flex items-center justify-between gap-2">
                      <span className="text-[10px] text-muted-foreground">
                        Temperament: {calf.temperament}
                      </span>
                      {calf.adoptionStatus === "Available" ? (
                        <Button size="sm" onClick={() => setApplyCalf(calf)}>
                          Apply to Adopt
                        </Button>
                      ) : (
                        <Button variant="outline" size="sm" disabled>
                          {calf.adoptionStatus}
                        </Button>
                      )}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </TabsContent>

        {/* Active Applications */}
        <TabsContent value="applications" className="space-y-3">
          {activeApplications.length === 0 ? (
            <Card className="p-8 text-center text-xs text-muted-foreground">
              No active adoption applications right now.
            </Card>
          ) : (
            activeApplications.map((app) => {
              const calf = maleCalves.find((c) => c.id === app.calfId);
              return (
                <Card key={app.id} className="p-4">
                  <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-forest">
                          {app.id}
                        </span>
                        <AdoptionStatusBadge status={app.status} />
                        <Badge variant={app.shelterVerified ? "success" : "warning"}>
                          <ShieldCheck className="h-3 w-3" />
                          {app.shelterVerified ? "Shelter Verified" : "Shelter Check Pending"}
                        </Badge>
                      </div>
                      <h3 className="text-sm font-semibold text-charcoal">
                        {app.applicantName} — {app.organization}
                      </h3>
                      <p className="text-xs text-muted-foreground">
                        For calf{" "}
                        <span className="font-semibold text-charcoal">
                          {calf ? `${calf.name} (${calf.id})` : app.calfId}
                        </span>{" "}
                        · {app.intendedPurpose} · {app.location} · Submitted{" "}
                        {formatDate(app.submittedDate)}
                      </p>
                      <p className="text-xs text-charcoal/85 bg-[#FAFAF6] border border-border/60 rounded-md px-3 py-2">
                        {app.reviewerNote}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <Button
                        size="sm"
                        onClick={() => advanceStatus(app.id, app.status)}
                      >
                        Advance Workflow
                      </Button>
                    </div>
                  </div>
                </Card>
              );
            })
          )}
        </TabsContent>

        {/* Adoption History */}
        <TabsContent value="history" className="space-y-3">
          {adoptionHistory.map((app) => {
            const calf = maleCalves.find((c) => c.id === app.calfId);
            return (
              <Card key={app.id} className="p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-forest">
                        {app.id}
                      </span>
                      <AdoptionStatusBadge status={app.status} />
                    </div>
                    <p className="text-sm font-semibold text-charcoal">
                      {calf ? `${calf.name} (${calf.id})` : app.calfId} →{" "}
                      {app.applicantName}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {app.organization} · {app.location} · {app.intendedPurpose}
                    </p>
                    <p className="text-xs text-charcoal/80">{app.reviewerNote}</p>
                  </div>
                  <span className="text-[11px] text-muted-foreground tabular-nums">
                    Applied {formatDate(app.submittedDate)}
                  </span>
                </div>
              </Card>
            );
          })}
        </TabsContent>
      </Tabs>

      <AdoptionDialog calf={applyCalf} onClose={() => setApplyCalf(null)} />
    </div>
  );
}
