"use client";

import React, { useState } from "react";
import Link from "next/link";
import { QRCodeSVG } from "qrcode.react";
import {
  QrCode,
  ExternalLink,
  Copy,
  CheckCircle2,
  Droplets,
  Building2,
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
import { Button } from "@/components/ui/button";
import {
  VerificationBadge,
  WelfareTierBadge,
} from "@/components/shared/status-badge";
import { formatDate } from "@/lib/utils";
import { toast } from "sonner";

export default function TraceabilityPage() {
  const { milkBatches, getFarmById, getCooperativeById } = useVeriHerd();
  const [selectedBatchId, setSelectedBatchId] = useState(
    milkBatches[0]?.id ?? "VH-MLK-2026-1223-A"
  );

  const batch =
    milkBatches.find((b) => b.id === selectedBatchId) ?? milkBatches[0];
  const coop = getCooperativeById(batch.cooperativeId);
  const participatingFarms = batch.participatingFarmIds
    .map((id) => getFarmById(id))
    .filter((f): f is NonNullable<typeof f> => Boolean(f));

  const consumerPath = `/traceability/${batch.id}`;

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(batch.qrPayloadUrl);
      toast.success("Batch traceability URL copied", {
        description: batch.qrPayloadUrl,
      });
    } catch {
      toast.info("Demo URL ready", { description: batch.qrPayloadUrl });
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Milk Batch Traceability"
        description="Pooled cooperative milk batch records linking participating farm welfare tiers, verification coverage, and consumer-facing QR disclosures."
        actions={
          <Button variant="outline" size="sm" asChild>
            <Link href={consumerPath}>
              <ExternalLink className="h-3.5 w-3.5" />
              Open Consumer View
            </Link>
          </Button>
        }
      />

      <EthicalNotice tone="amber" title="Mandatory Pooled Batch Disclaimer">
        Pooled milk batch information provides transparency about participating farms and recorded welfare information. It does not establish the welfare status of every individual animal contributing to the batch.
      </EthicalNotice>

      <div className="grid gap-4 lg:grid-cols-3">
        {/* Batch Selector List */}
        <Card className="flex flex-col">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2">
              <Droplets className="h-4 w-4 text-forest" />
              Collection Batches ({milkBatches.length})
            </CardTitle>
            <CardDescription>
              Select a batch to inspect farms, QR code, and consumer preview.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {milkBatches.map((b) => {
              const active = b.id === batch.id;
              return (
                <button
                  key={b.id}
                  type="button"
                  onClick={() => setSelectedBatchId(b.id)}
                  className={`w-full rounded-lg border p-3 text-left transition-all cursor-pointer ${
                    active
                      ? "border-forest bg-sage-soft/55 ring-1 ring-forest/20"
                      : "border-border bg-white hover:border-sage"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-[11px] font-semibold text-forest">
                      {b.id}
                    </span>
                    <VerificationBadge status={b.verificationStatus} />
                  </div>
                  <p className="mt-1.5 text-xs font-medium text-charcoal">
                    {formatDate(b.collectionDate)} · {b.shift} Shift
                  </p>
                  <p className="text-[11px] text-muted-foreground mt-0.5">
                    {b.totalVolumeLitres} L · {b.participatingFarmIds.length} farm
                    {b.participatingFarmIds.length === 1 ? "" : "s"} ·{" "}
                    {b.incentiveBand}
                  </p>
                </button>
              );
            })}
          </CardContent>
        </Card>

        {/* Batch Details + Participating Farms */}
        <Card className="lg:col-span-2">
          <CardHeader className="pb-3 flex flex-row flex-wrap items-start justify-between gap-2">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-semibold text-forest">
                  {batch.id}
                </span>
                <VerificationBadge status={batch.verificationStatus} />
                <Badge
                  variant={
                    batch.incentiveBand === "Bonus Band A" ? "success" : "secondary"
                  }
                >
                  {batch.incentiveBand}
                </Badge>
              </div>
              <CardTitle className="mt-1.5">{batch.chillingCenter}</CardTitle>
              <CardDescription>
                {coop?.name} · Batch code {batch.batchCode} · Collected{" "}
                {formatDate(batch.collectionDate)} ({batch.shift})
              </CardDescription>
            </div>
            <div className="text-right">
              <p className="text-2xl font-semibold text-charcoal tabular-nums">
                {batch.totalVolumeLitres} L
              </p>
              <p className="text-[11px] text-muted-foreground">
                {batch.qualityCheckStatus}
              </p>
            </div>
          </CardHeader>

          <CardContent className="space-y-5">
            {/* Evidence coverage bars */}
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-lg border border-border bg-[#FAFAF6] p-3.5 space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-muted-foreground">Verified Evidence</span>
                  <span className="font-semibold text-forest tabular-nums">
                    {batch.verifiedEvidencePercent}%
                  </span>
                </div>
                <div className="h-1.5 rounded-full bg-muted overflow-hidden">
                  <div
                    className="h-full rounded-full bg-forest"
                    style={{ width: `${batch.verifiedEvidencePercent}%` }}
                  />
                </div>
              </div>
              <div className="rounded-lg border border-border bg-[#FAFAF6] p-3.5 space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-muted-foreground">Animal Record Coverage</span>
                  <span className="font-semibold text-charcoal tabular-nums">
                    {batch.animalCoveragePercent}%
                  </span>
                </div>
                <div className="h-1.5 rounded-full bg-muted overflow-hidden">
                  <div
                    className="h-full rounded-full bg-sage"
                    style={{ width: `${batch.animalCoveragePercent}%` }}
                  />
                </div>
              </div>
            </div>

            {/* Participating Farms */}
            <div className="space-y-2.5">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                <Building2 className="h-3.5 w-3.5" />
                Participating Farms ({participatingFarms.length})
              </h4>
              <div className="grid gap-2.5 sm:grid-cols-2">
                {participatingFarms.map((farm) => (
                  <div
                    key={farm.id}
                    className="rounded-lg border border-border p-3 space-y-1.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="text-xs font-semibold text-charcoal">
                          {farm.name}
                        </p>
                        <p className="text-[11px] text-muted-foreground">
                          {farm.village}, {farm.district} · {farm.shedType}
                        </p>
                      </div>
                      <VerificationBadge status={farm.verificationStatus} />
                    </div>
                    <div className="flex items-center justify-between pt-1">
                      <WelfareTierBadge tier={farm.welfareTier} />
                      <span className="text-[10px] text-muted-foreground tabular-nums">
                        Cov. {farm.dataCoveragePercent}%
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-border bg-[#FAFAF6] p-3 text-xs text-charcoal/90 leading-relaxed">
              <span className="font-semibold text-forest">Batch Note: </span>
              {batch.notes}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* QR Code + Consumer Preview */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2">
              <QrCode className="h-4 w-4 text-forest" />
              QR Code Preview
            </CardTitle>
            <CardDescription>
              Printable label code linking consumers to the public batch transparency page (demo URL).
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col sm:flex-row items-center gap-6">
            <div className="rounded-xl border border-border bg-white p-4 shadow-2xs shrink-0">
              <QRCodeSVG
                value={batch.qrPayloadUrl}
                size={148}
                fgColor="#10392E"
                bgColor="#FFFFFF"
                level="M"
              />
            </div>
            <div className="space-y-2.5 text-xs flex-1 min-w-0">
              <div>
                <p className="text-[11px] text-muted-foreground">Batch Reference</p>
                <p className="font-mono font-semibold text-charcoal">{batch.id}</p>
              </div>
              <div>
                <p className="text-[11px] text-muted-foreground">Encoded Demo URL</p>
                <p className="font-mono text-[11px] text-forest break-all">
                  {batch.qrPayloadUrl}
                </p>
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                <Button variant="outline" size="sm" onClick={copyLink}>
                  <Copy className="h-3.5 w-3.5" />
                  Copy URL
                </Button>
                <Button size="sm" asChild>
                  <Link href={consumerPath}>
                    <ExternalLink className="h-3.5 w-3.5" />
                    Preview Full Page
                  </Link>
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Inline Consumer Card Preview */}
        <Card className="border-forest/20 overflow-hidden">
          <div className="bg-[#10392E] px-5 py-4 text-white flex items-center justify-between gap-2">
            <div>
              <p className="text-[10px] uppercase tracking-wider text-[#A8B9A0] font-semibold">
                Consumer-Facing Preview
              </p>
              <h3 className="text-sm font-semibold mt-0.5">{coop?.name}</h3>
            </div>
            <ShieldCheck className="h-5 w-5 text-[#A8B9A0]" />
          </div>
          <CardContent className="p-5 space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-border/60 pb-2.5">
              <div>
                <p className="font-semibold text-charcoal">
                  Collected {formatDate(batch.collectionDate)} ({batch.shift})
                </p>
                <p className="text-[11px] text-muted-foreground">
                  {batch.chillingCenter}
                </p>
              </div>
              <Badge
                variant={
                  batch.qualityCheckStatus === "Passed — Lab Verified"
                    ? "success"
                    : "warning"
                }
              >
                <CheckCircle2 className="h-3 w-3" />
                {batch.qualityCheckStatus}
              </Badge>
            </div>
            <p className="text-charcoal/90 leading-relaxed">
              This pooled milk batch originates from{" "}
              <span className="font-semibold">{participatingFarms.length}</span>{" "}
              participating cooperative farm
              {participatingFarms.length === 1 ? "" : "s"} with{" "}
              <span className="font-semibold text-forest">
                {batch.verifiedEvidencePercent}% verified welfare evidence
              </span>{" "}
              recorded in VeriHerd.
            </p>
            <p className="rounded-md border border-dashed border-[#D8CEAC] bg-[#FBF6EA] px-3 py-2 text-[11px] text-[#6D4800] leading-relaxed">
              Pooled milk batch information provides transparency about participating farms and recorded welfare information. It does not establish the welfare status of every individual animal contributing to the batch.
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
