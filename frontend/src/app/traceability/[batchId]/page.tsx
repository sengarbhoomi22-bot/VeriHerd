"use client";

import React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { ArrowLeft, ShieldCheck, CheckCircle2, AlertCircle, Building2 } from "lucide-react";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  VerificationBadge,
  WelfareTierBadge,
} from "@/components/shared/status-badge";
import { formatDate } from "@/lib/utils";

export default function ConsumerBatchPage() {
  const params = useParams<{ batchId: string }>();
  const batchId = params?.batchId;
  const { milkBatches, getFarmById, getCooperativeById } = useVeriHerd();

  const batch = milkBatches.find((b) => b.id === batchId);

  if (!batch) {
    return (
      <Card className="max-w-lg mx-auto p-8 text-center space-y-3">
        <AlertCircle className="h-8 w-8 text-amber-muted mx-auto" />
        <h2 className="text-base font-semibold text-charcoal">
          Milk batch not found
        </h2>
        <Button variant="outline" size="sm" asChild>
          <Link href="/traceability">
            <ArrowLeft className="h-4 w-4" />
            Back to Traceability
          </Link>
        </Button>
      </Card>
    );
  }

  const coop = getCooperativeById(batch.cooperativeId);
  const farms = batch.participatingFarmIds
    .map((id) => getFarmById(id))
    .filter((f): f is NonNullable<typeof f> => Boolean(f));

  return (
    <div className="max-w-2xl mx-auto space-y-5">
      <div className="flex items-center justify-between no-print">
        <Button variant="ghost" size="sm" asChild className="-ml-2">
          <Link href="/traceability">
            <ArrowLeft className="h-4 w-4" />
            Back to Traceability Console
          </Link>
        </Button>
        <Badge variant="warning">Demo Consumer Page</Badge>
      </div>

      <Card className="overflow-hidden border-forest/25">
        <div className="bg-[#10392E] px-6 py-6 text-white">
          <div className="flex items-start justify-between gap-4">
            <div className="space-y-1">
              <div className="inline-flex items-center gap-1.5 text-[11px] font-medium text-[#C6D5BE] uppercase tracking-wider">
                <ShieldCheck className="h-3.5 w-3.5" />
                VeriHerd Verified Traceability Disclosure
              </div>
              <h1 className="text-xl font-semibold tracking-tight">
                {coop?.name}
              </h1>
              <p className="text-xs text-white/75">
                Batch {batch.batchCode} · {batch.chillingCenter}
              </p>
            </div>
            <div className="rounded-lg bg-white p-2 shrink-0 hidden sm:block">
              <QRCodeSVG value={batch.qrPayloadUrl} size={64} fgColor="#10392E" />
            </div>
          </div>
        </div>

        <CardContent className="p-6 space-y-5 text-xs">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="rounded-lg bg-[#FAFAF6] border border-border p-3">
              <p className="text-[10px] text-muted-foreground uppercase">Collected</p>
              <p className="font-semibold text-charcoal mt-0.5">
                {formatDate(batch.collectionDate)}
              </p>
            </div>
            <div className="rounded-lg bg-[#FAFAF6] border border-border p-3">
              <p className="text-[10px] text-muted-foreground uppercase">Volume</p>
              <p className="font-semibold text-charcoal mt-0.5 tabular-nums">
                {batch.totalVolumeLitres} L
              </p>
            </div>
            <div className="rounded-lg bg-[#FAFAF6] border border-border p-3">
              <p className="text-[10px] text-muted-foreground uppercase">Verified Evidence</p>
              <p className="font-semibold text-forest mt-0.5 tabular-nums">
                {batch.verifiedEvidencePercent}%
              </p>
            </div>
            <div className="rounded-lg bg-[#FAFAF6] border border-border p-3">
              <p className="text-[10px] text-muted-foreground uppercase">Status</p>
              <p className="font-semibold text-charcoal mt-0.5">
                {batch.verificationStatus}
              </p>
            </div>
          </div>

          <div className="space-y-2.5">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
              <Building2 className="h-3.5 w-3.5" />
              Contributing Cooperative Farms
            </h2>
            {farms.map((farm) => (
              <div
                key={farm.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-3.5"
              >
                <div>
                  <p className="font-semibold text-charcoal text-xs">{farm.name}</p>
                  <p className="text-[11px] text-muted-foreground">
                    {farm.village}, {farm.district}, {farm.state} · {farm.shedType}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <WelfareTierBadge tier={farm.welfareTier} />
                  <VerificationBadge status={farm.verificationStatus} />
                </div>
              </div>
            ))}
          </div>

          <div className="flex items-start gap-2 rounded-lg border border-[#C5D6BF] bg-[#E9EFE6] p-3.5 text-[#174B3B]">
            <CheckCircle2 className="h-4 w-4 mt-0.5 shrink-0" />
            <p className="leading-relaxed">{batch.notes}</p>
          </div>

          <div className="rounded-lg border border-[#E9CFA0] bg-[#FBF6EA] p-3.5 text-[#6D4800] leading-relaxed">
            <p className="font-semibold mb-1">Important Transparency Disclaimer</p>
            Pooled milk batch information provides transparency about participating farms and recorded welfare information. It does not establish the welfare status of every individual animal contributing to the batch.
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
