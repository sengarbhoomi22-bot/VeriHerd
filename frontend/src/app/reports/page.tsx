"use client";

import React, { useMemo, useState } from "react";
import {
  Printer,
  Download,
  ShieldCheck,
  HeartPulse,
  Baby,
  Building2,
  ClipboardCheck,
  FileBarChart2,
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
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  AdoptionStatusBadge,
  RecoveryStatusBadge,
  VerificationBadge,
  WelfareTierBadge,
} from "@/components/shared/status-badge";
import { exportToCsv } from "@/lib/csv";
import { formatDate } from "@/lib/utils";
import { toast } from "sonner";

type ReportCategory =
  | "welfare"
  | "reproductive"
  | "recovery"
  | "calfcare"
  | "farm"
  | "cooperative";

const CATEGORIES: Array<{
  id: ReportCategory;
  label: string;
  desc: string;
  icon: typeof ShieldCheck;
}> = [
  {
    id: "welfare",
    label: "Animal Welfare Report",
    desc: "Provisional scores, tiers & data coverage.",
    icon: ShieldCheck,
  },
  {
    id: "reproductive",
    label: "Reproductive Health Report",
    desc: "AI, pregnancy, calving & complication logs.",
    icon: HeartPulse,
  },
  {
    id: "recovery",
    label: "Recovery Follow-up Report",
    desc: "Case outcomes, response times & vet checks.",
    icon: ClipboardCheck,
  },
  {
    id: "calfcare",
    label: "Calf Adoption Report",
    desc: "Male calf care milestones & placements.",
    icon: Baby,
  },
  {
    id: "farm",
    label: "Farm Performance Report",
    desc: "Animal counts, shed types & verification.",
    icon: Building2,
  },
  {
    id: "cooperative",
    label: "Cooperative Summary",
    desc: "Union-level overview & pooled batch readiness.",
    icon: FileBarChart2,
  },
];

export default function ReportsPage() {
  const {
    cooperatives,
    farms,
    animals,
    reproductiveEvents,
    recoveryCases,
    maleCalves,
    milkBatches,
    getFarmById,
    getAnimalById,
  } = useVeriHerd();

  const [category, setCategory] = useState<ReportCategory>("welfare");
  const [farmFilter, setFarmFilter] = useState("all");
  const [dateFrom, setDateFrom] = useState("2026-07-01");
  const [dateTo, setDateTo] = useState("2026-12-31");

  const filteredFarms = useMemo(
    () => farms.filter((f) => farmFilter === "all" || f.id === farmFilter),
    [farms, farmFilter]
  );
  const filteredAnimals = useMemo(
    () => animals.filter((a) => farmFilter === "all" || a.farmId === farmFilter),
    [animals, farmFilter]
  );
  const filteredEvents = useMemo(
    () =>
      reproductiveEvents.filter(
        (e) =>
          (farmFilter === "all" || e.farmId === farmFilter) &&
          e.eventDate >= dateFrom &&
          e.eventDate <= dateTo
      ),
    [reproductiveEvents, farmFilter, dateFrom, dateTo]
  );
  const filteredCases = useMemo(
    () =>
      recoveryCases.filter(
        (c) =>
          (farmFilter === "all" || c.farmId === farmFilter) &&
          c.openedDate >= dateFrom &&
          c.openedDate <= dateTo
      ),
    [recoveryCases, farmFilter, dateFrom, dateTo]
  );
  const filteredCalves = useMemo(
    () => maleCalves.filter((c) => farmFilter === "all" || c.farmId === farmFilter),
    [maleCalves, farmFilter]
  );

  const activeCategoryMeta = CATEGORIES.find((c) => c.id === category)!;

  const handlePrint = () => {
    window.print();
  };

  const handleExportCsv = () => {
    const filename = `veriherd-${category}-report-${dateFrom}-to-${dateTo}.csv`;
    if (category === "welfare" || category === "farm") {
      exportToCsv(
        filename,
        [
          "Farm ID",
          "Farm Name",
          "District",
          "Shed Type",
          "Provisional Score",
          "Welfare Tier",
          "Data Coverage (%)",
          "Confidence",
          "Verification Status",
        ],
        filteredFarms.map((f) => [
          f.code,
          f.name,
          f.district,
          f.shedType,
          f.provisionalWelfareScore,
          f.welfareTier,
          f.dataCoveragePercent,
          f.confidenceLevel,
          f.verificationStatus,
        ])
      );
    } else if (category === "reproductive") {
      exportToCsv(
        filename,
        [
          "Event ID",
          "Animal ID",
          "Type",
          "Date",
          "Title",
          "Evidence Source",
          "Verification",
        ],
        filteredEvents.map((e) => [
          e.id,
          e.animalId,
          e.eventType,
          e.eventDate,
          e.title,
          e.evidenceSource,
          e.verificationStatus,
        ])
      );
    } else if (category === "recovery") {
      exportToCsv(
        filename,
        [
          "Case ID",
          "Animal ID",
          "Category",
          "Opened",
          "Status",
          "Response Hours",
          "Assigned Vet",
          "Verification",
        ],
        filteredCases.map((c) => [
          c.id,
          c.animalId,
          c.category,
          c.openedDate,
          c.status,
          c.responseTimeHours,
          c.assignedVet,
          c.verificationStatus,
        ])
      );
    } else if (category === "calfcare") {
      exportToCsv(
        filename,
        [
          "Calf ID",
          "Name",
          "Species",
          "Breed",
          "Age (mo)",
          "Colostrum Recorded",
          "Health Record",
          "Adoption Status",
        ],
        filteredCalves.map((c) => [
          c.id,
          c.name,
          c.species,
          c.breed,
          c.ageMonths,
          c.colostrumFedRecorded ? "Yes" : "Not Recorded",
          c.healthRecordStatus,
          c.adoptionStatus,
        ])
      );
    } else {
      exportToCsv(
        filename,
        ["Cooperative", "Code", "District", "State", "Farms", "Batches"],
        cooperatives.map((c) => [
          c.name,
          c.code,
          c.district,
          c.state,
          farms.filter((f) => f.cooperativeId === c.id).length,
          milkBatches.filter((b) => b.cooperativeId === c.id).length,
        ])
      );
    }
    toast.success(`Exported ${filename}`, {
      description: "Contains provisional demo data for review.",
    });
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Reports & Cooperative Summaries"
        description="Generate print-friendly summaries and CSV exports across welfare, reproductive care, recovery, CalfCare, and cooperative batches."
        actions={
          <>
            <Button variant="outline" size="sm" onClick={handleExportCsv}>
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </Button>
            <Button size="sm" onClick={handlePrint}>
              <Printer className="h-3.5 w-3.5" />
              Print Report
            </Button>
          </>
        }
      />

      {/* Print-only header */}
      <div className="print-only border-b border-border pb-3 mb-4">
        <h1 className="text-lg font-semibold">
          VeriHerd – ReproCare 360 | {activeCategoryMeta.label}
        </h1>
        <p className="text-xs text-muted-foreground">
          Period: {formatDate(dateFrom)} to {formatDate(dateTo)} · Generated from Demo Data
        </p>
      </div>

      {/* Report Category Selector */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 no-print">
        {CATEGORIES.map((cat) => {
          const Icon = cat.icon;
          const active = cat.id === category;
          return (
            <button
              key={cat.id}
              type="button"
              onClick={() => setCategory(cat.id)}
              className={`flex items-start gap-3 rounded-xl border p-4 text-left transition-all cursor-pointer ${
                active
                  ? "border-forest bg-sage-soft/50 ring-1 ring-forest/20"
                  : "border-border bg-white hover:border-sage"
              }`}
            >
              <div
                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${
                  active ? "bg-forest text-white" : "bg-sage-soft text-forest"
                }`}
              >
                <Icon className="h-4 w-4" />
              </div>
              <div>
                <p className="text-xs font-semibold text-charcoal">{cat.label}</p>
                <p className="text-[11px] text-muted-foreground mt-0.5 leading-snug">
                  {cat.desc}
                </p>
              </div>
            </button>
          );
        })}
      </div>

      {/* Filters */}
      <Card className="no-print">
        <CardContent className="p-4 grid gap-3 sm:grid-cols-3">
          <div className="space-y-1.5">
            <Label htmlFor="rep-farm">Farm Filter</Label>
            <select
              id="rep-farm"
              value={farmFilter}
              onChange={(e) => setFarmFilter(e.target.value)}
              className="flex h-9 w-full rounded-md border border-input bg-white px-3 text-xs"
            >
              <option value="all">All Member Farms</option>
              {farms.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name} ({f.district})
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="rep-from">From Date</Label>
            <Input
              id="rep-from"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="h-9 text-xs"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="rep-to">To Date</Label>
            <Input
              id="rep-to"
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="h-9 text-xs"
            />
          </div>
        </CardContent>
      </Card>

      {/* Report Preview */}
      <Card className="print-card">
        <CardHeader className="pb-3 border-b border-border/70">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>{activeCategoryMeta.label}</CardTitle>
              <CardDescription>
                {activeCategoryMeta.desc} · Date window: {formatDate(dateFrom)} –{" "}
                {formatDate(dateTo)}
              </CardDescription>
            </div>
            <Badge variant="warning">Provisional Demo Output</Badge>
          </div>
        </CardHeader>

        <CardContent className="p-5 space-y-5">
          {/* Summary Stats Strip */}
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="rounded-lg border border-border bg-[#FAFAF6] p-3">
              <p className="text-[11px] text-muted-foreground">Farms in Scope</p>
              <p className="text-lg font-semibold text-charcoal tabular-nums">
                {filteredFarms.length}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-[#FAFAF6] p-3">
              <p className="text-[11px] text-muted-foreground">Registered Animals</p>
              <p className="text-lg font-semibold text-charcoal tabular-nums">
                {filteredAnimals.length}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-[#FAFAF6] p-3">
              <p className="text-[11px] text-muted-foreground">Events in Period</p>
              <p className="text-lg font-semibold text-charcoal tabular-nums">
                {filteredEvents.length}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-[#FAFAF6] p-3">
              <p className="text-[11px] text-muted-foreground">Recovery Cases</p>
              <p className="text-lg font-semibold text-charcoal tabular-nums">
                {filteredCases.length}
              </p>
            </div>
          </div>

          {/* Dynamic Report Table */}
          {(category === "welfare" || category === "farm") && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Farm</TableHead>
                  <TableHead>Shed Type</TableHead>
                  <TableHead>Animals</TableHead>
                  <TableHead>Provisional Score</TableHead>
                  <TableHead>Welfare Tier</TableHead>
                  <TableHead>Data Coverage</TableHead>
                  <TableHead>Verification</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredFarms.map((f) => (
                  <TableRow key={f.id}>
                    <TableCell className="text-xs">
                      <p className="font-semibold text-charcoal">{f.name}</p>
                      <p className="text-[10px] text-muted-foreground">
                        {f.code} · {f.village}, {f.district}
                      </p>
                    </TableCell>
                    <TableCell className="text-xs">{f.shedType}</TableCell>
                    <TableCell className="text-xs tabular-nums">
                      {animals.filter((a) => a.farmId === f.id).length}
                    </TableCell>
                    <TableCell className="text-xs font-semibold text-forest tabular-nums">
                      {f.provisionalWelfareScore}/100
                    </TableCell>
                    <TableCell>
                      <WelfareTierBadge tier={f.welfareTier} />
                    </TableCell>
                    <TableCell className="text-xs tabular-nums">
                      {f.dataCoveragePercent}% ({f.confidenceLevel})
                    </TableCell>
                    <TableCell>
                      <VerificationBadge status={f.verificationStatus} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}

          {category === "reproductive" && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Date</TableHead>
                  <TableHead>Animal</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Summary</TableHead>
                  <TableHead>Recorded By</TableHead>
                  <TableHead>Verification</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredEvents.map((e) => {
                  const animal = getAnimalById(e.animalId);
                  return (
                    <TableRow key={e.id}>
                      <TableCell className="text-xs tabular-nums whitespace-nowrap">
                        {formatDate(e.eventDate)}
                      </TableCell>
                      <TableCell className="text-xs font-medium">
                        {animal ? `${animal.name} (${e.animalId})` : e.animalId}
                      </TableCell>
                      <TableCell className="text-xs">{e.eventType}</TableCell>
                      <TableCell className="text-xs">{e.title}</TableCell>
                      <TableCell className="text-xs">{e.recordedBy}</TableCell>
                      <TableCell>
                        <VerificationBadge status={e.verificationStatus} />
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}

          {category === "recovery" && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Case ID</TableHead>
                  <TableHead>Animal</TableHead>
                  <TableHead>Category</TableHead>
                  <TableHead>Opened</TableHead>
                  <TableHead>Response Time</TableHead>
                  <TableHead>Assigned Vet</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredCases.map((rc) => {
                  const animal = getAnimalById(rc.animalId);
                  return (
                    <TableRow key={rc.id}>
                      <TableCell className="font-mono text-xs">{rc.id}</TableCell>
                      <TableCell className="text-xs font-medium">
                        {animal ? `${animal.name} (${rc.animalId})` : rc.animalId}
                      </TableCell>
                      <TableCell className="text-xs">{rc.category}</TableCell>
                      <TableCell className="text-xs tabular-nums">
                        {formatDate(rc.openedDate)}
                      </TableCell>
                      <TableCell className="text-xs font-semibold text-forest tabular-nums">
                        {rc.responseTimeHours} hrs
                      </TableCell>
                      <TableCell className="text-xs">{rc.assignedVet}</TableCell>
                      <TableCell>
                        <RecoveryStatusBadge status={rc.status} />
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}

          {category === "calfcare" && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Calf ID</TableHead>
                  <TableHead>Name</TableHead>
                  <TableHead>Breed</TableHead>
                  <TableHead>Farm</TableHead>
                  <TableHead>Colostrum</TableHead>
                  <TableHead>Health Record</TableHead>
                  <TableHead>Adoption Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredCalves.map((c) => (
                  <TableRow key={c.id}>
                    <TableCell className="font-mono text-xs">{c.id}</TableCell>
                    <TableCell className="text-xs font-medium">{c.name}</TableCell>
                    <TableCell className="text-xs">{c.breed}</TableCell>
                    <TableCell className="text-xs">
                      {getFarmById(c.farmId)?.name ?? c.farmId}
                    </TableCell>
                    <TableCell className="text-xs">
                      {c.colostrumFedRecorded ? "Recorded" : "Not Recorded"}
                    </TableCell>
                    <TableCell>
                      <VerificationBadge status={c.healthRecordStatus} />
                    </TableCell>
                    <TableCell>
                      <AdoptionStatusBadge status={c.adoptionStatus} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}

          {category === "cooperative" && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Cooperative Union</TableHead>
                  <TableHead>Code</TableHead>
                  <TableHead>Location</TableHead>
                  <TableHead>Member Farms</TableHead>
                  <TableHead>Milk Batches</TableHead>
                  <TableHead>Total Volume</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {cooperatives.map((c) => {
                  const unionBatches = milkBatches.filter(
                    (b) => b.cooperativeId === c.id
                  );
                  const vol = unionBatches.reduce(
                    (s, b) => s + b.totalVolumeLitres,
                    0
                  );
                  return (
                    <TableRow key={c.id}>
                      <TableCell className="text-xs font-semibold text-charcoal">
                        {c.name}
                      </TableCell>
                      <TableCell className="font-mono text-xs">{c.code}</TableCell>
                      <TableCell className="text-xs">
                        {c.district}, {c.state}
                      </TableCell>
                      <TableCell className="text-xs tabular-nums">
                        {farms.filter((f) => f.cooperativeId === c.id).length}
                      </TableCell>
                      <TableCell className="text-xs tabular-nums">
                        {unionBatches.length}
                      </TableCell>
                      <TableCell className="text-xs font-semibold tabular-nums">
                        {vol} L
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}

          <EthicalNotice>
            This report is generated from illustrative demo records. Provisional welfare scores do not replace veterinary inspection, and missing entries are explicitly retained as &ldquo;Not Recorded&rdquo; or &ldquo;Not Verified&rdquo;.
          </EthicalNotice>
        </CardContent>
      </Card>
    </div>
  );
}
