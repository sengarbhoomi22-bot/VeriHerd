"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  Plus,
  HeartPulse,
  Baby,
  CalendarCheck,
  AlertTriangle,
  Syringe,
  CheckCircle2,
  ClipboardCheck,
  Clock,
} from "lucide-react";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { PageHeader } from "@/components/shared/page-header";
import { EthicalNotice } from "@/components/shared/ethical-notice";
import { StatCard } from "@/components/shared/stat-card";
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
} from "@/components/shared/status-badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { AddEventDialog } from "@/components/reproductive/add-event-dialog";
import { formatDate, formatRelativeDays } from "@/lib/utils";
import { toast } from "sonner";
import type { ReproductiveEventType } from "@/types";

export default function ReproductiveCarePage() {
  const {
    reproductiveEvents,
    recoveryCases,
    vetFollowUps,
    getAnimalById,
    getFarmById,
    getFilteredFarmIds,
    updateRecoveryCaseStatus,
    updateFollowUpStatus,
  } = useVeriHerd();

  const scopeFarmIds = getFilteredFarmIds();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [defaultEventType, setDefaultEventType] =
    useState<ReproductiveEventType>("Artificial Insemination");
  const [timelineFilter, setTimelineFilter] = useState<string>("all");

  const events = useMemo(
    () =>
      reproductiveEvents
        .filter((e) => scopeFarmIds.includes(e.farmId))
        .sort((a, b) => b.eventDate.localeCompare(a.eventDate)),
    [reproductiveEvents, scopeFarmIds]
  );

  const cases = useMemo(
    () => recoveryCases.filter((rc) => scopeFarmIds.includes(rc.farmId)),
    [recoveryCases, scopeFarmIds]
  );

  const followUps = useMemo(
    () => vetFollowUps.filter((fu) => scopeFarmIds.includes(fu.farmId)),
    [vetFollowUps, scopeFarmIds]
  );

  const openModal = (type: ReproductiveEventType) => {
    setDefaultEventType(type);
    setDialogOpen(true);
  };

  const filteredEvents = useMemo(
    () =>
      timelineFilter === "all"
        ? events
        : events.filter((e) => e.eventType === timelineFilter),
    [events, timelineFilter]
  );

  const aiEvents = events.filter((e) => e.eventType === "Artificial Insemination");
  const pregEvents = events.filter((e) => e.eventType === "Pregnancy Confirmation");
  const calvingEvents = events.filter((e) => e.eventType === "Calving");
  const complicationEvents = events.filter((e) => e.eventType === "Complication");

  return (
    <div className="space-y-5">
      <PageHeader
        title="Reproductive Care"
        description="Structured lifetime records for insemination, pregnancy confirmation, calving, complication observations, recovery cases, and veterinary follow-ups."
        actions={
          <Button onClick={() => openModal("Artificial Insemination")}>
            <Plus className="h-4 w-4" />
            Record Event
          </Button>
        }
      />

      <EthicalNotice title="Clinical Boundary Notice">
        VeriHerd records factual events and verification states to support veterinary professionals. It does not generate automatic medical diagnoses or prescribe treatments.
      </EthicalNotice>

      {/* Quick Action Buttons */}
      <div className="flex flex-wrap gap-2">
        {(
          [
            ["Artificial Insemination", Syringe, "Log Insemination"],
            ["Pregnancy Confirmation", ClipboardCheck, "Confirm Pregnancy"],
            ["Calving", Baby, "Record Calving"],
            ["Complication", AlertTriangle, "Log Complication"],
            ["Recovery Case", HeartPulse, "Open Recovery Case"],
            ["Veterinary Follow-up", CalendarCheck, "Schedule Follow-up"],
          ] as const
        ).map(([type, Icon, label]) => (
          <Button
            key={type}
            variant="outline"
            size="sm"
            onClick={() => openModal(type)}
            className="bg-white"
          >
            <Icon className="h-3.5 w-3.5 text-forest" />
            {label}
          </Button>
        ))}
      </div>

      {/* KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="AI Records"
          value={aiEvents.length}
          helper="Straw & technician linked"
          icon={Syringe}
        />
        <StatCard
          label="Pregnancy Confirmations"
          value={pregEvents.length}
          helper={`${pregEvents.filter((e) => e.verificationStatus === "Verified").length} vet-verified`}
          icon={ClipboardCheck}
        />
        <StatCard
          label="Active Recovery Cases"
          value={cases.filter((c) => c.status !== "Resolved — Vet Cleared").length}
          helper={`${cases.length} total cases logged`}
          icon={HeartPulse}
          tone="warning"
        />
        <StatCard
          label="Overdue Follow-ups"
          value={followUps.filter((f) => f.status === "Overdue").length}
          helper={`${followUps.filter((f) => f.status === "Upcoming").length} upcoming checks`}
          icon={Clock}
          tone={followUps.some((f) => f.status === "Overdue") ? "danger" : "default"}
        />
      </div>

      <Tabs defaultValue="timeline">
        <TabsList>
          <TabsTrigger value="timeline">Event Timeline ({events.length})</TabsTrigger>
          <TabsTrigger value="recovery">Recovery Cases ({cases.length})</TabsTrigger>
          <TabsTrigger value="followups">Vet Follow-ups ({followUps.length})</TabsTrigger>
          <TabsTrigger value="records">Records by Type</TabsTrigger>
        </TabsList>

        {/* Timeline Tab */}
        <TabsContent value="timeline" className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-muted-foreground">Filter:</span>
            {[
              "all",
              "Artificial Insemination",
              "Pregnancy Confirmation",
              "Calving",
              "Complication",
              "Recovery Case",
              "Veterinary Follow-up",
            ].map((type) => (
              <button
                key={type}
                type="button"
                onClick={() => setTimelineFilter(type)}
                className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                  timelineFilter === type
                    ? "border-forest bg-forest text-white"
                    : "border-border bg-white text-charcoal hover:bg-muted"
                }`}
              >
                {type === "all" ? "All Events" : type}
              </button>
            ))}
          </div>

          <Card>
            <CardContent className="p-5">
              <ol className="relative border-l border-border ml-2 space-y-5">
                {filteredEvents.map((ev) => {
                  const animal = getAnimalById(ev.animalId);
                  const farm = getFarmById(ev.farmId);
                  return (
                    <li key={ev.id} className="ml-5 space-y-1.5">
                      <span className="absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full bg-forest ring-4 ring-white" />
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant="outline">{ev.eventType}</Badge>
                          <Link
                            href={`/animals/${ev.animalId}`}
                            className="font-mono text-xs font-semibold text-forest hover:underline"
                          >
                            {animal ? `${animal.name} (${ev.animalId})` : ev.animalId}
                          </Link>
                          <span className="text-xs font-semibold text-charcoal">
                            — {ev.title}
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
                          {farm?.name} · Recorded by {ev.recordedBy}
                        </span>
                        {ev.sireOrBullCode && (
                          <Badge variant="neutral">Sire: {ev.sireOrBullCode}</Badge>
                        )}
                        {ev.estimatedDueDate && (
                          <Badge variant="info">
                            Due: {formatDate(ev.estimatedDueDate)}
                          </Badge>
                        )}
                        {ev.recoveryCaseId && (
                          <Badge variant="warning">Case: {ev.recoveryCaseId}</Badge>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ol>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Recovery Cases Tab */}
        <TabsContent value="recovery" className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            {cases.map((rc) => {
              const animal = getAnimalById(rc.animalId);
              const farm = getFarmById(rc.farmId);
              return (
                <Card key={rc.id} className="flex flex-col">
                  <CardHeader className="pb-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-forest">
                          {rc.id}
                        </span>
                        <RecoveryStatusBadge status={rc.status} />
                      </div>
                      <VerificationBadge status={rc.verificationStatus} />
                    </div>
                    <CardTitle className="mt-1">{rc.caseTitle}</CardTitle>
                    <CardDescription>
                      <Link
                        href={`/animals/${rc.animalId}`}
                        className="font-medium text-forest hover:underline"
                      >
                        {animal ? `${animal.name} (${rc.animalId})` : rc.animalId}
                      </Link>{" "}
                      · {farm?.name} · Opened {formatDate(rc.openedDate)}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="flex-1 flex flex-col justify-between gap-3">
                    <div className="space-y-2.5 text-xs">
                      <p className="text-charcoal/90 leading-relaxed">
                        {rc.careProtocolNote}
                      </p>
                      <div className="grid grid-cols-2 gap-2 rounded-lg border border-border bg-[#FAFAF6] p-3 text-[11px]">
                        <div>
                          <span className="text-muted-foreground block">Assigned Vet</span>
                          <span className="font-medium text-charcoal">{rc.assignedVet}</span>
                        </div>
                        <div>
                          <span className="text-muted-foreground block">Farm Response Time</span>
                          <span className="font-semibold text-forest tabular-nums">
                            {rc.responseTimeHours} hours (tracked positively)
                          </span>
                        </div>
                        <div>
                          <span className="text-muted-foreground block">Next Follow-up</span>
                          <span className="font-medium text-charcoal">
                            {rc.nextFollowUpDate ? formatDate(rc.nextFollowUpDate) : "Cleared"}
                          </span>
                        </div>
                        <div>
                          <span className="text-muted-foreground block">Withdrawal End</span>
                          <span className="font-medium text-charcoal">
                            {rc.withdrawalPeriodEnd
                              ? formatDate(rc.withdrawalPeriodEnd)
                              : "None Recorded"}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-border/60">
                      {rc.status !== "Monitoring Progress" &&
                        rc.status !== "Resolved — Vet Cleared" && (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => {
                              updateRecoveryCaseStatus(
                                rc.id,
                                "Monitoring Progress",
                                "Transitioned to active monitoring."
                              );
                              toast.success(`${rc.id} set to Monitoring Progress`);
                            }}
                          >
                            Move to Monitoring
                          </Button>
                        )}
                      {rc.status !== "Resolved — Vet Cleared" && (
                        <Button
                          size="sm"
                          onClick={() => {
                            updateRecoveryCaseStatus(
                              rc.id,
                              "Resolved — Vet Cleared",
                              "Recovery completed and cleared in demo workflow."
                            );
                            toast.success(`${rc.id} marked Vet Cleared`);
                          }}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Mark Vet Cleared
                        </Button>
                      )}
                      <Button variant="ghost" size="sm" asChild className="ml-auto">
                        <Link href={`/animals/${rc.animalId}`}>Open Animal</Link>
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </TabsContent>

        {/* Vet Follow-ups Tab */}
        <TabsContent value="followups">
          <Card>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>ID</TableHead>
                  <TableHead>Animal</TableHead>
                  <TableHead>Reason</TableHead>
                  <TableHead>Assigned Vet</TableHead>
                  <TableHead>Scheduled</TableHead>
                  <TableHead>Priority</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {followUps.map((fu) => {
                  const animal = getAnimalById(fu.animalId);
                  return (
                    <TableRow key={fu.id}>
                      <TableCell className="font-mono text-xs">{fu.id}</TableCell>
                      <TableCell className="text-xs font-medium">
                        <Link
                          href={`/animals/${fu.animalId}`}
                          className="text-forest hover:underline"
                        >
                          {animal ? `${animal.name} (${fu.animalId})` : fu.animalId}
                        </Link>
                      </TableCell>
                      <TableCell className="text-xs max-w-[260px]">{fu.reason}</TableCell>
                      <TableCell className="text-xs">{fu.assignedVet}</TableCell>
                      <TableCell className="text-xs tabular-nums whitespace-nowrap">
                        {formatDate(fu.scheduledDate)}
                        <span className="block text-[10px] text-muted-foreground">
                          {formatRelativeDays(fu.scheduledDate)}
                        </span>
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={
                            fu.priority === "Urgent"
                              ? "danger"
                              : fu.priority === "Important"
                              ? "warning"
                              : "neutral"
                          }
                        >
                          {fu.priority}
                        </Badge>
                      </TableCell>
                      <TableCell>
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
                      </TableCell>
                      <TableCell className="text-right">
                        {fu.status !== "Completed" ? (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => {
                              updateFollowUpStatus(fu.id, "Completed");
                              toast.success(`Follow-up ${fu.id} marked completed`);
                            }}
                          >
                            Complete
                          </Button>
                        ) : (
                          <span className="text-[11px] text-muted-foreground">Done</span>
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </Card>
        </TabsContent>

        {/* Summary by Type Tab */}
        <TabsContent value="records" className="grid gap-4 md:grid-cols-2">
          {[
            { title: "Artificial Insemination", list: aiEvents },
            { title: "Pregnancy Confirmations", list: pregEvents },
            { title: "Calving Records", list: calvingEvents },
            { title: "Complication Observations", list: complicationEvents },
          ].map((group) => (
            <Card key={group.title}>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">
                  {group.title} ({group.list.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5">
                {group.list.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No records in scope.</p>
                ) : (
                  group.list.map((ev) => (
                    <div
                      key={ev.id}
                      className="rounded-lg border border-border p-3 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <Link
                          href={`/animals/${ev.animalId}`}
                          className="font-mono font-semibold text-forest hover:underline"
                        >
                          {ev.animalId}
                        </Link>
                        <span className="text-[10px] text-muted-foreground">
                          {formatDate(ev.eventDate)}
                        </span>
                      </div>
                      <p className="font-medium text-charcoal">{ev.title}</p>
                      <VerificationBadge status={ev.verificationStatus} />
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          ))}
        </TabsContent>
      </Tabs>

      <AddEventDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        defaultEventType={defaultEventType}
      />
    </div>
  );
}
