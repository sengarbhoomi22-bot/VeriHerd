"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ShieldCheck, QrCode } from "lucide-react";
import { BRAND } from "@/lib/brand";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type { PublicMilkBatchResponse } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ErrorState, LoadingState } from "@/components/shared/state-views";

export default function PublicMilkBatchQrPage() {
  const params = useParams<{ batchId: string }>();
  const qrCode = decodeURIComponent(params.batchId);
  const [data, setData] = useState<PublicMilkBatchResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ac = new AbortController();
    setLoading(true);
    setError(null);
    void vatasaraApi.traceability
      .getPublicMilkBatch(qrCode, ac.signal)
      .then((res) => {
        if (!ac.signal.aborted) setData(res);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(
          err instanceof ApiError
            ? err.detail
            : "Unable to verify this milk batch QR code."
        );
      })
      .finally(() => {
        if (!ac.signal.aborted) setLoading(false);
      });
    return () => ac.abort();
  }, [qrCode]);

  return (
    <div className="min-h-screen bg-warm py-10 px-4">
      <div className="max-w-2xl mx-auto space-y-4">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-md bg-forest text-white flex items-center justify-center">
            <QrCode className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-semibold text-charcoal">
              {BRAND.name} Public Milk Batch Verification
            </h1>
            <p className="text-xs text-muted-foreground">
              Privacy-safe cooperative traceability summary (QR: {qrCode})
            </p>
          </div>
        </div>

        {loading && <LoadingState label="Verifying published milk batch..." />}
        {error && <ErrorState title="Verification unavailable" message={error} />}

        {data && (
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between">
                <CardTitle className="text-base">{data.batch_code}</CardTitle>
                <Badge className="bg-sage-soft text-deep-green border-0">
                  <ShieldCheck className="h-3.5 w-3.5 mr-1" />
                  Published
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-md border border-border bg-warm/50 p-3">
                <div>
                  <span className="text-muted-foreground">Collection Window</span>
                  <p className="font-medium text-charcoal mt-0.5">
                    {new Date(data.collection_period_start).toLocaleDateString()} →{" "}
                    {new Date(data.collection_period_end).toLocaleDateString()}
                  </p>
                </div>
                <div>
                  <span className="text-muted-foreground">Total Batch Volume</span>
                  <p className="font-medium text-charcoal mt-0.5">
                    {data.total_volume} {data.volume_unit}
                  </p>
                </div>
                <div>
                  <span className="text-muted-foreground">Published At</span>
                  <p className="font-medium text-charcoal mt-0.5">
                    {new Date(data.published_at).toLocaleString()}
                  </p>
                </div>
              </div>

              <div className="space-y-2">
                <h3 className="font-semibold text-charcoal">Verified Welfare Tier Aggregates</h3>
                {data.tier_aggregates.length === 0 ? (
                  <p className="text-muted-foreground">No tier shares recorded.</p>
                ) : (
                  <div className="space-y-1.5">
                    {data.tier_aggregates.map((agg, idx) => (
                      <div key={idx} className="flex justify-between rounded border border-border px-3 py-2">
                        <span className="capitalize font-medium">{agg.tier.replace(/_/g, " ")}</span>
                        <span className="text-muted-foreground">
                          {agg.total_share_value} {agg.share_unit} ({agg.share_percent}%)
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <p className="text-[11px] text-muted-foreground border-t border-border pt-3">
                {data.privacy_note}
              </p>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
