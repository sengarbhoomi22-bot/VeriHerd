"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  Search,
  Bell,
  AlertTriangle,
  CheckCircle2,
  UserCheck,
  FilterX,
  Clock,
} from "lucide-react";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { PageHeader } from "@/components/shared/page-header";
import { EthicalNotice } from "@/components/shared/ethical-notice";
import { StatCard } from "@/components/shared/stat-card";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import {
  AlertStatusBadge,
  EvidenceSourceBadge,
  SeverityBadge,
} from "@/components/shared/status-badge";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { AlertDetailDialog } from "@/components/alerts/alert-detail-dialog";
import { formatDate, formatDateTime, formatRelativeDays } from "@/lib/utils";
import { toast } from "sonner";
import type { WelfareAlert } from "@/types";

export default function AlertsPage() {
  const {
    alerts,
    vetFollowUps,
    getFarmById,
    getAnimalById,
    getFilteredFarmIds,
    updateAlert,
    updateFollowUpStatus,
  } = useVeriHerd();

  const scopeFarmIds = getFilteredFarmIds();
  const [query, setQuery] = useState("");
  const [severityFilter, setSeverityFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [selectedAlert, setSelectedAlert] = useState<WelfareAlert | null>(null);

  const scopedAlerts = useMemo(
    () => alerts.filter((a) => scopeFarmIds.includes(a.farmId)),
    [alerts, scopeFarmIds]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return scopedAlerts
      .filter((a) => {
        if (!q) return true;
        return (
          a.title.toLowerCase().includes(q) ||
          a.description.toLowerCase().includes(q) ||
          a.id.toLowerCase().includes(q) ||
          (a.animalId ?? "").toLowerCase().includes(q)
        );
      })
      .filter((a) => severityFilter === "all" || a.severity === severityFilter)
      .filter((a) => categoryFilter === "all" || a.category === categoryFilter)
      .filter((a) => statusFilter === "all" || a.status === statusFilter);
  }, [scopedAlerts, query, severityFilter, categoryFilter, statusFilter]);

  const scopedFollowUps = useMemo(
    () => vetFollowUps.filter((f) => scopeFarmIds.includes(f.farmId)),
    [vetFollowUps, scopeFarmIds]
  );

  const hasFilters =
    query !== "" ||
    severityFilter !== "all" ||
    categoryFilter !== "all" ||
    statusFilter !== "all";

  return (
    <div className="space-y-5">
      <PageHeader
        title="Alerts & Follow-ups"
        description="Actionable queue for veterinary follow-ups, recovery reminders, and clearly labelled simulated behavioural/environmental alerts."
      />

      <EthicalNotice tone="amber" title="Source Transparency">
        Alerts originating from Smart Shed behaviour rules or environmental thresholds are explicitly tagged <span className="font-semibold">Simulated</span> until real sensors or cameras are connected. Overdue scheduling reminders never imply cruelty findings.
      </EthicalNotice>

      {/* Summary KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Open Alerts"
          value={scopedAlerts.filter((a) => a.status === "Open").length}
          helper="Awaiting initial review"
          icon={Bell}
          tone="danger"
        />
        <StatCard
          label="Assigned to Vet"
          value={scopedAlerts.filter((a) => a.status === "Assigned").length}
          helper="Action delegated to clinician"
          icon={UserCheck}
          tone="warning"
        />
        <StatCard
          label="Critical Severity"
          value={scopedAlerts.filter((a) => a.severity === "Critical").length}
          helper="Prioritize scheduling confirmation"
          icon={AlertTriangle}
          tone="danger"
        />
        <StatCard
          label="Reviewed / Resolved"
          value={
            scopedAlerts.filter(
              (a) => a.status === "Reviewed" || a.status === "Resolved"
            ).length
          }
          helper="Documented in demo session"
          icon={CheckCircle2}
        />
      </div>

      {/* Filters */}
      <Card>
        <CardContent className="p-4">
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-5">
            <div className="relative lg:col-span-2">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search alert title, ID, or animal ID…"
                className="pl-9 text-xs h-9"
              />
            </div>

            <select
              aria-label="Filter by severity"
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs"
            >
              <option value="all">All Severities</option>
              <option value="Critical">Critical</option>
              <option value="Warning">Warning</option>
              <option value="Info">Info</option>
            </select>

            <select
              aria-label="Filter by category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs"
            >
              <option value="all">All Categories</option>
              <option value="Overdue Vet Follow-up">Overdue Vet Follow-up</option>
              <option value="Upcoming Follow-up">Upcoming Follow-up</option>
              <option value="Recovery Monitoring">Recovery Monitoring</option>
              <option value="Behaviour Anomaly">Behaviour Anomaly</option>
              <option value="Environmental Alert">Environmental Alert</option>
            </select>

            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="h-9 rounded-md border border-input bg-white px-2.5 text-xs"
            >
              <option value="all">All Statuses</option>
              <option value="Open">Open</option>
              <option value="Assigned">Assigned</option>
              <option value="Reviewed">Reviewed</option>
              <option value="Resolved">Resolved</option>
            </select>
          </div>
          {hasFilters && (
            <div className="mt-3 flex justify-end border-t border-border/60 pt-2">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setQuery("");
                  setSeverityFilter("all");
                  setCategoryFilter("all");
                  setStatusFilter("all");
                }}
              >
                <FilterX className="h-3.5 w-3.5" />
                Reset filters
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Alert List */}
      <div className="space-y-3">
        {filtered.length === 0 ? (
          <EmptyState
            icon={CheckCircle2}
            title="No alerts match your filters"
            description="Adjust filters to inspect other alerts, or view upcoming veterinary follow-ups below."
          />
        ) : (
          filtered.map((al) => {
            const farm = getFarmById(al.farmId);
            const animal = al.animalId ? getAnimalById(al.animalId) : undefined;
            return (
              <Card
                key={al.id}
                className="p-4 hover:border-sage transition-colors"
              >
                <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                  <div className="space-y-1.5 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-[10px] font-semibold text-muted-foreground">
                        {al.id}
                      </span>
                      <SeverityBadge severity={al.severity} />
                      <AlertStatusBadge status={al.status} />
                      <Badge variant="outline">{al.category}</Badge>
                      <EvidenceSourceBadge source={al.evidenceSource} />
                    </div>
                    <h3 className="text-sm font-semibold text-charcoal">
                      {al.title}
                    </h3>
                    <p className="text-xs text-muted-foreground leading-relaxed max-w-3xl">
                      {al.description}
                    </p>
                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted-foreground pt-1">
                      <span>{farm?.name}</span>
                      {animal && (
                        <Link
                          href={`/animals/${animal.id}`}
                          className="font-medium text-forest hover:underline"
                        >
                          {animal.name} ({animal.id})
                        </Link>
                      )}
                      <span>
                        Assigned: {al.assignedVet ?? "Unassigned"}
                      </span>
                      <span>{formatDateTime(al.createdAt)}</span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {al.status === "Open" && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          updateAlert(al.id, { status: "Reviewed" });
                          toast.success(`${al.id} marked as reviewed`);
                        }}
                      >
                        Mark Reviewed
                      </Button>
                    )}
                    <Button size="sm" onClick={() => setSelectedAlert(al)}>
                      Manage / Assign
                    </Button>
                  </div>
                </div>
              </Card>
            );
          })
        )}
      </div>

      {/* Follow-ups Quick Management Section */}
      <Card>
        <div className="border-b border-border px-5 py-4 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-charcoal flex items-center gap-2">
              <Clock className="h-4 w-4 text-forest" />
              Linked Veterinary Follow-up Schedule
            </h3>
            <p className="text-xs text-muted-foreground">
              Update completion status directly from the Alerts queue.
            </p>
          </div>
        </div>
        <CardContent className="p-4 grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {scopedFollowUps.map((fu) => {
            const animal = getAnimalById(fu.animalId);
            return (
              <div
                key={fu.id}
                className="rounded-lg border border-border p-3.5 space-y-2 flex flex-col justify-between"
              >
                <div className="space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <Link
                      href={`/animals/${fu.animalId}`}
                      className="text-xs font-semibold text-forest hover:underline"
                    >
                      {animal ? `${animal.name} (${fu.animalId})` : fu.animalId}
                    </Link>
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
                  <p className="text-xs text-charcoal">{fu.reason}</p>
                  <p className="text-[11px] text-muted-foreground">
                    {fu.assignedVet} · {formatDate(fu.scheduledDate)} (
                    {formatRelativeDays(fu.scheduledDate)})
                  </p>
                </div>
                {fu.status !== "Completed" && (
                  <div className="flex items-center gap-2 pt-2 border-t border-border/60">
                    <Button
                      variant="outline"
                      size="sm"
                      className="flex-1"
                      onClick={() => {
                        updateFollowUpStatus(fu.id, "Completed");
                        toast.success(`Follow-up ${fu.id} completed`);
                      }}
                    >
                      Mark Complete
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        updateFollowUpStatus(fu.id, "Rescheduled");
                        toast.info(`Follow-up ${fu.id} flagged for reschedule`);
                      }}
                    >
                      Reschedule
                    </Button>
                  </div>
                )}
              </div>
            );
          })}
        </CardContent>
      </Card>

      <AlertDetailDialog
        alert={selectedAlert}
        onClose={() => setSelectedAlert(null)}
      />
    </div>
  );
}
