"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ShieldCheck, QrCode } from "lucide-react";
import { BRAND } from "@/lib/brand";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type { PublicMilkBatchResponse, PublicTierAggregate } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ErrorState, LoadingState } from "@/components/shared/state-views";
import { formatDate, formatNumber, useLanguage, useTranslations } from "@/i18n";

export default function PublicMilkBatchQrPage() {
  const t = useTranslations();
  const { language } = useLanguage();
  const params = useParams<{ batchId: string }>();
  const qrCode = decodeURIComponent(params.batchId);
  const [data, setData] = useState<PublicMilkBatchResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [apiErrorDetail, setApiErrorDetail] = useState<string | null>(null);
  const [hasFallbackError, setHasFallbackError] = useState(false);

  const error =
    apiErrorDetail ??
    (hasFallbackError ? t.traceability.batchDetails.errorFallback : null);

  const formatDecimal = (value: string) => {
    const parsed = Number(value);
    return Number.isFinite(parsed)
      ? formatNumber(parsed, language, { maximumFractionDigits: 4 })
      : value;
  };

  const formatUnit = (
    unit: PublicMilkBatchResponse["volume_unit"] | PublicTierAggregate["share_unit"]
  ) => {
    switch (unit) {
      case "litres":
        return t.traceability.batchDetails.unitLitres;
      case "kg":
        return t.traceability.batchDetails.unitKg;
      case "percent":
        return t.traceability.batchDetails.unitPercent;
      default:
        return unit;
    }
  };

  const formatTier = (tier: PublicTierAggregate["tier"]) => {
    switch (tier) {
      case "gold":
        return t.traceability.batchDetails.tierGold;
      case "silver":
        return t.traceability.batchDetails.tierSilver;
      case "bronze":
        return t.traceability.batchDetails.tierBronze;
      case "needs_support":
        return t.traceability.batchDetails.tierNeedsSupport;
      case "not_verified":
        return t.traceability.batchDetails.tierNotVerified;
      default:
        return String(tier).replace(/_/g, " ");
    }
  };

  useEffect(() => {
    const ac = new AbortController();
    setLoading(true);
    setApiErrorDetail(null);
    setHasFallbackError(false);
    void vatasaraApi.traceability
      .getPublicMilkBatch(qrCode, ac.signal)
      .then((res) => {
        if (!ac.signal.aborted) setData(res);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (err instanceof ApiError) {
          setApiErrorDetail(err.detail);
        } else {
          setHasFallbackError(true);
        }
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
            <QrCode className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-base font-semibold text-charcoal">
              {BRAND.name} {t.traceability.batchDetails.pageTitle}
            </h1>
            <p className="text-xs text-muted-foreground">
              {t.traceability.batchDetails.pageSubtitle} (
              {t.traceability.batchDetails.qrCodeLabel}: {qrCode})
            </p>
          </div>
        </div>

        {loading && (
          <LoadingState label={t.traceability.batchDetails.loadingLabel} />
        )}
        {error && (
          <ErrorState
            title={t.traceability.batchDetails.errorTitle}
            message={error}
          />
        )}

        {data && (
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between">
                <CardTitle className="text-base">{data.batch_code}</CardTitle>
                <Badge className="bg-sage-soft text-deep-green border-0">
                  <ShieldCheck className="h-3.5 w-3.5 mr-1" aria-hidden="true" />
                  {t.traceability.batchDetails.statusPublished}
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-md border border-border bg-warm/50 p-3">
                <div>
                  <span className="text-muted-foreground">
                    {t.traceability.batchDetails.collectionWindow}
                  </span>
                  <p className="font-medium text-charcoal mt-0.5">
                    {formatDate(data.collection_period_start, language)} →{" "}
                    {formatDate(data.collection_period_end, language)}
                  </p>
                </div>
                <div>
                  <span className="text-muted-foreground">
                    {t.traceability.batchDetails.totalBatchVolume}
                  </span>
                  <p className="font-medium text-charcoal mt-0.5">
                    {formatDecimal(data.total_volume)} {formatUnit(data.volume_unit)}
                  </p>
                </div>
                <div>
                  <span className="text-muted-foreground">
                    {t.traceability.batchDetails.publishedAt}
                  </span>
                  <p className="font-medium text-charcoal mt-0.5">
                    {formatDate(data.published_at, language, {
                      year: "numeric",
                      month: "short",
                      day: "numeric",
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </p>
                </div>
              </div>

              <div className="space-y-2">
                <h3 className="font-semibold text-charcoal">
                  {t.traceability.batchDetails.verifiedTierAggregates}
                </h3>
                {data.tier_aggregates.length === 0 ? (
                  <p className="text-muted-foreground">
                    {t.traceability.batchDetails.noTierShares}
                  </p>
                ) : (
                  <div className="space-y-1.5">
                    {data.tier_aggregates.map((agg, idx) => (
                      <div key={idx} className="flex justify-between rounded border border-border px-3 py-2">
                        <span className="font-medium">{formatTier(agg.tier)}</span>
                        <span className="text-muted-foreground">
                          {formatDecimal(agg.total_share_value)}{" "}
                          {formatUnit(agg.share_unit)} ({formatDecimal(agg.share_percent)}%)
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
