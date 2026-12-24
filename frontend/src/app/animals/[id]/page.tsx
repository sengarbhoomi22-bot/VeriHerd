"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  Calendar,
  MapPin,
  ShieldCheck,
  Stethoscope,
  ClipboardPlus,
  HeartPulse,
  Baby,
  AlertCircle,
  CheckCircle2,
} from "lucide-react";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import {
  EvidenceSourceBadge,
  RecoveryStatusBadge,
  VerificationBadge,
  WelfareTierBadge,
} from "@/components/shared/status-badge";
import { EthicalNotice } from "@/components/shared/ethical-notice";
import { AddEventDialog } from "@/components/reproductive/add-event-dialog";
import { formatAgeFromMonths, formatDate, formatDateTime } from "@/lib/utils";
import { toast } from "sonner";

export default function AnimalDetailPage() {
  const params = useParams<{ id: string }>();
  const animalId = params?.id;
  const {
    getAnimalById,
    getFarmById,
    reproductiveEvents,
    recoveryCases,
    vetFollowUps,
    welfareAssessments,
    maleCalves,
    activities,
    updateRecoveryCaseStatus,
  } = useVeriHerd();

  const [addEventOpen, setAddEventOpen] = useState(false);

  const animal = getAnimalById(animalId);
  const farm = animal ? getFarmById(animal.farmId) : undefined;

  const animalEvents = useMemo(
    () =>
      reproductiveEvents
        .filter((e) => e.animalId === animalId)
        .sort((a, b) => b.eventDate.localeCompare(a.eventDate)),
    [reproductiveEvents, animalId]
  );

  const calvings = animalEvents.filter((e) => e.eventType === "Calving");
  const complications = animalEvents.filter((e) => e.eventType === "Complication");
  const animalCases = recoveryCases.filter((rc) => rc.animalId === animalId);
  const animalFollowUps = vetFollowUps.filter((fu) => fu.animalId === animalId);
  const linkedCalves = maleCalves.filter((c) => c.damAnimalId === animalId);
  const animalActivities = activities.filter((a) => a.animalId === animalId);
  const farmWelfare = animal
    ? welfareAssessments.find((w) => w.farmId === animal.farmId)
    : undefined;

  if (!animal) {
    return (
      <Card className="p-8 text-center space-y-3">
        <AlertCircle className="h-8 w-8 text-amber-muted mx-auto" />
        <h2 className="text-base font-semibold text-charcoal">
          Animal record not found
        </h2>
        <p className="text-xs text-muted-foreground">
          No animal matches ID <span className="font-mono">{animalId}</span>.
        </p>
        <Button variant="outline" size="sm" asChild>
          <Link href="/animals">
            <ArrowLeft className="h-4 w-4" />
            Back to Animals
          </Link>
        </Button>
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      {/* Breadcrumb Back */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button variant="ghost" size="sm" asChild className="-ml-2">
          <Link href="/animals">
            <ArrowLeft className="h-4 w-4" />
            Back to Directory
          </Link>
        </Button>
        <Button size="sm" onClick={() => setAddEventOpen(true)}>
          <ClipboardPlus className="h-4 w-4" />
          Record Reproductive Event
        </Button>
      </div>

      {/* Hero Profile Header */}
      <Card>
        <CardContent className="p-5 sm:p-6">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-md bg-sage-soft px-2 py-0.5 font-mono text-xs font-semibold text-forest">
                  {animal.id}
                </span>
                <WelfareTierBadge tier={animal.welfareTier} />
                <VerificationBadge status={animal.verificationStatus} />
              </div>
              <h1 className="text-2xl font-semibold tracking-tight text-charcoal">
                {animal.name}
                <span className="ml-2 text-sm font-normal text-muted-foreground">
                  {animal.breed} · {animal.species}
                </span>
              </h1>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5" />
                  {farm?.name ?? animal.farmId} ({animal.housingPen})
                </span>
                <span className="inline-flex items-center gap-1">
                  <Calendar className="h-3.5 w-3.5" />
                  Age: {formatAgeFromMonths(animal.ageMonths)} (DOB {formatDate(animal.dateOfBirth)})
                </span>
                <span className="inline-flex items-center gap-1">
                  <Stethoscope className="h-3.5 w-3.5" />
                  Last Vet Check: {formatDate(animal.lastVetCheck)}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 shrink-0">
              <div className="rounded-lg border border-border bg-[#FAFAF6] px-3 py-2">
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">
                  Ear Tag ID
                </p>
                <p className="text-xs font-mono font-semibold text-charcoal mt-0.5">
                  {animal.earTagId}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-[#FAFAF6] px-3 py-2">
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">
                  Repro Status
                </p>
                <p className="text-xs font-semibold text-forest mt-0.5">
                  {animal.reproductiveStatus}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-[#FAFAF6] px-3 py-2">
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">
                  Recovery Cases
                </p>
                <p className="text-xs font-semibold text-charcoal mt-0.5 tabular-nums">
                  {animalCases.filter((c) => c.status !== "Resolved — Vet Cleared").length} active / {animalCases.length} total
                </p>
              </div>
              <div className="rounded-lg border border-border bg-[#FAFAF6] px-3 py-2">
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">
                  Weight
                </p>
                <p className="text-xs font-semibold text-charcoal mt-0.5 tabular-nums">
                  {animal.weightKg ? `${animal.weightKg} kg` : "Not Recorded"}
                </p>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Structured Detail Tabs */}
      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview & ID</TabsTrigger>
          <TabsTrigger value="reproductive">
            Reproductive History ({animalEvents.length})
          </TabsTrigger>
          <TabsTrigger value="recovery">
            Recovery & Vet Visits ({animalCases.length + animalFollowUps.length})
          </TabsTrigger>
          <TabsTrigger value="welfare">Welfare Indicators</TabsTrigger>
          <TabsTrigger value="activity">Recent Activity</TabsTrigger>
        </TabsList>

        {/* Overview Tab */}
        <TabsContent value="overview" className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader className="pb-3">
                <CardTitle>Basic & Identification Details</CardTitle>
                <CardDescription>
                  Permanent lifetime identity fields maintained across lactations.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-xs">
                  {[
                    ["VeriHerd Animal ID", animal.id],
                    ["INAPH Ear Tag ID", animal.earTagId],
                    ["Species", animal.species],
                    ["Breed", animal.breed],
                    ["Sex", animal.sex],
                    ["Coat Color", animal.coatColor],
                    [
                      "Lactation Number",
                      animal.lactationNumber !== null
                        ? `Lactation ${animal.lactationNumber}`
                        : "Not Recorded",
                    ],
                    ["Housing Pen / Stall", animal.housingPen],
                    ["Lifecycle Status", animal.lifecycleStatus],
                    [
                      "Attending Vet",
                      animal.lastVetName ?? "Not Recorded",
                    ],
                  ].map(([k, v]) => (
                    <div key={k} className="border-b border-border/50 pb-2">
                      <dt className="text-[11px] text-muted-foreground">{k}</dt>
                      <dd className="font-medium text-charcoal mt-0.5">{v}</dd>
                    </div>
                  ))}
                </dl>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-3">
                <CardTitle>Current Welfare & Observation Note</CardTitle>
                <CardDescription>
                  Non-diagnostic manual & verified record summary.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="rounded-lg border border-border bg-[#FAFAF6] p-3.5 text-xs text-charcoal leading-relaxed">
                  {animal.bodyConditionNote ?? "Not Recorded — awaiting baseline veterinary check."}
                </div>

                {linkedCalves.length > 0 && (
                  <div className="space-y-2">
                    <p className="text-xs font-semibold text-charcoal flex items-center gap-1.5">
                      <Baby className="h-4 w-4 text-forest" />
                      Linked Offspring in CalfCare
                    </p>
                    {linkedCalves.map((calf) => (
                      <Link
                        key={calf.id}
                        href="/calfcare"
                        className="flex items-center justify-between rounded-lg border border-border p-3 hover:border-sage transition-colors text-xs"
                      >
                        <div>
                          <p className="font-semibold text-charcoal">
                            {calf.name} ({calf.id})
                          </p>
                          <p className="text-[11px] text-muted-foreground">
                            Male calf · Born {formatDate(calf.dateOfBirth)}
                          </p>
                        </div>
                        <Badge variant="info">{calf.adoptionStatus}</Badge>
                      </Link>
                    ))}
                  </div>
                )}

                <EthicalNotice>
                  Illness or complication entries do not reduce this animal&apos;s welfare score. VeriHerd evaluates how promptly farms detect, report, and complete veterinary recovery follow-ups.
                </EthicalNotice>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* Reproductive History Tab */}
        <TabsContent value="reproductive" className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <Card className="p-4">
              <p className="text-xs text-muted-foreground">Total Logged Events</p>
              <p className="text-2xl font-semibold text-charcoal mt-1 tabular-nums">
                {animalEvents.length}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-muted-foreground">Calving Records</p>
              <p className="text-2xl font-semibold text-charcoal mt-1 tabular-nums">
                {calvings.length}
              </p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-muted-foreground">Complication Observations</p>
              <p className="text-2xl font-semibold text-charcoal mt-1 tabular-nums">
                {complications.length}
              </p>
            </Card>
          </div>

          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Lifetime Reproductive Event Timeline</CardTitle>
              <CardDescription>
                AI, pregnancy confirmations, calvings, and complications linked to {animal.id}.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {animalEvents.length === 0 ? (
                <p className="text-xs text-muted-foreground py-6">
                  Not Recorded — no reproductive events logged for this animal yet.
                </p>
              ) : (
                <ol className="relative border-l border-border ml-2 space-y-5">
                  {animalEvents.map((ev) => (
                    <li key={ev.id} className="ml-5 space-y-1.5">
                      <span className="absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full bg-forest ring-4 ring-white" />
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant="outline">{ev.eventType}</Badge>
                          <span className="text-xs font-semibold text-charcoal">
                            {ev.title}
                          </span>
                        </div>
                        <span className="text-[11px] text-muted-foreground tabular-nums">
                          {formatDate(ev.eventDate)}
                        </span>
                      </div>
                      <p className="text-xs text-muted-foreground leading-relaxed">
                        {ev.notes}
                      </p>
                      <div className="flex flex-wrap items-center gap-2 pt-0.5">
                        <VerificationBadge status={ev.verificationStatus} />
                        <EvidenceSourceBadge source={ev.evidenceSource} />
                        <span className="text-[11px] text-muted-foreground">
                          Recorded by {ev.recordedBy}
                        </span>
                        {ev.recoveryCaseId && (
                          <Badge variant="warning">Linked: {ev.recoveryCaseId}</Badge>
                        )}
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Recovery & Vet Visits Tab */}
        <TabsContent value="recovery" className="space-y-4">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2">
                <HeartPulse className="h-4 w-4 text-forest" />
                Recovery Cases ({animalCases.length})
              </CardTitle>
              <CardDescription>
                Same linked cases displayed across the Reproductive Care module.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {animalCases.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4">
                  No recovery cases recorded for {animal.name}.
                </p>
              ) : (
                animalCases.map((rc) => (
                  <div
                    key={rc.id}
                    className="rounded-xl border border-border bg-[#FAFAF6] p-4 space-y-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-forest">
                            {rc.id}
                          </span>
                          <RecoveryStatusBadge status={rc.status} />
                          <VerificationBadge status={rc.verificationStatus} />
                        </div>
                        <p className="text-sm font-semibold text-charcoal mt-1">
                          {rc.caseTitle}
                        </p>
                        <p className="text-[11px] text-muted-foreground mt-0.5">
                          Opened {formatDate(rc.openedDate)} · Assigned vet: {rc.assignedVet} · Response time: {rc.responseTimeHours}h
                        </p>
                      </div>
                      {rc.status !== "Resolved — Vet Cleared" && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            updateRecoveryCaseStatus(
                              rc.id,
                              "Resolved — Vet Cleared",
                              "Cleared during demo profile review."
                            );
                            toast.success(`Updated ${rc.id} to Vet Cleared`);
                          }}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Mark Vet Cleared
                        </Button>
                      )}
                    </div>
                    <p className="text-xs text-charcoal/90 leading-relaxed">
                      {rc.careProtocolNote}
                    </p>
                    {rc.withdrawalPeriodEnd && (
                      <Badge variant="warning">
                        Milk withdrawal period through {formatDate(rc.withdrawalPeriodEnd)}
                      </Badge>
                    )}
                    <div className="border-t border-border/70 pt-2.5 space-y-1.5">
                      <p className="text-[11px] font-semibold text-muted-foreground">
                        Progress Notes
                      </p>
                      {rc.progressNotes.map((pn) => (
                        <div
                          key={pn.id}
                          className="flex flex-wrap items-baseline justify-between gap-2 text-xs bg-white rounded-md border border-border/70 px-3 py-2"
                        >
                          <span className="text-charcoal">
                            <span className="font-medium">{pn.author}:</span> {pn.note}
                          </span>
                          <span className="text-[10px] text-muted-foreground shrink-0">
                            {formatDate(pn.date)} · {pn.verified ? "Verified" : "Manual"}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Scheduled Veterinary Visits & Follow-ups</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {animalFollowUps.length === 0 ? (
                <p className="text-xs text-muted-foreground py-3">
                  No scheduled veterinary follow-ups logged.
                </p>
              ) : (
                animalFollowUps.map((fu) => (
                  <div
                    key={fu.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border p-3 text-xs"
                  >
                    <div>
                      <p className="font-medium text-charcoal">{fu.reason}</p>
                      <p className="text-[11px] text-muted-foreground">
                        {fu.assignedVet} · Scheduled {formatDate(fu.scheduledDate)}
                      </p>
                    </div>
                    <Badge
                      variant={
                        fu.status === "Overdue"
                          ? "danger"
                          : fu.status === "Completed"
                          ? "success"
                          : "info"
                      }
                    >
                      {fu.status}
                    </Badge>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Welfare Indicators Tab */}
        <TabsContent value="welfare" className="space-y-4">
          <EthicalNotice title="Farm-Level Provisional Indicators">
            Individual animals inherit housing and feeding context from{" "}
            <span className="font-medium">{farm?.name}</span>, combined with individual reproductive recovery responsiveness. All scores shown are provisional demo indicators.
          </EthicalNotice>
          <div className="grid gap-3 md:grid-cols-2">
            {(farmWelfare?.indicators ?? []).map((ind) => (
              <Card key={ind.id} className="p-4 space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-mono text-[10px] text-muted-foreground">
                      {ind.code}
                    </p>
                    <p className="text-xs font-semibold text-charcoal">{ind.name}</p>
                  </div>
                  <span className="text-sm font-semibold text-forest tabular-nums">
                    {ind.provisionalScore !== null ? `${ind.provisionalScore}/100` : "Not Recorded"}
                  </span>
                </div>
                <p className="text-[11px] text-muted-foreground leading-relaxed">
                  {ind.rationale}
                </p>
                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  <VerificationBadge status={ind.verificationStatus} />
                  <EvidenceSourceBadge source={ind.evidenceSource} />
                </div>
              </Card>
            ))}
          </div>
          <Button variant="outline" size="sm" asChild>
            <Link href="/welfare">
              <ShieldCheck className="h-4 w-4" />
              Open Full Welfare Assessment
            </Link>
          </Button>
        </TabsContent>

        {/* Activity Tab */}
        <TabsContent value="activity">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Recent Activity for {animal.name}</CardTitle>
            </CardHeader>
            <CardContent>
              {animalActivities.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4">
                  No recent activity items linked directly to {animal.id}.
                </p>
              ) : (
                <ul className="space-y-3">
                  {animalActivities.map((act) => (
                    <li
                      key={act.id}
                      className="rounded-lg border border-border p-3 space-y-1 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-charcoal">{act.title}</span>
                        <span className="text-[10px] text-muted-foreground">
                          {formatDateTime(act.timestamp)}
                        </span>
                      </div>
                      <p className="text-muted-foreground">{act.detail}</p>
                      <EvidenceSourceBadge source={act.evidenceSource} />
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      <AddEventDialog
        open={addEventOpen}
        onOpenChange={setAddEventOpen}
        defaultAnimalId={animal.id}
      />
    </div>
  );
}
