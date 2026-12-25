"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  QrCode,
  Plus,
  CheckCircle2,
  ExternalLink,
  FileCheck2,
  Calculator,
  ShieldAlert,
} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { toast } from "sonner";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { veriherdApi } from "@/services/veriherd-api";
import type {
  BatchFarmShareResponse,
  BonusRunDetailResponse,
  BonusRunResponse,
  CooperativeResponse,
  MilkBatchResponse,
  PassportConsentResponse,
  SharedWelfarePassportResponse,
  WelfarePassportResponse,
} from "@/types/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ErrorState, LoadingState } from "@/components/shared/state-views";

export default function TraceabilityPage() {
  const { cooperativeMemberships, farmMemberships } = useAuth();
  const [coops, setCoops] = useState<CooperativeResponse[]>([]);
  const [selectedCoopId, setSelectedCoopId] = useState("");
  const [batches, setBatches] = useState<MilkBatchResponse[]>([]);
  const [sharesByBatch, setSharesByBatch] = useState<
    Record<string, BatchFarmShareResponse[]>
  >({});
  const [bonusRuns, setBonusRuns] = useState<BonusRunResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Create batch
  const [batchCode, setBatchCode] = useState("");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [totalVolume, setTotalVolume] = useState("");
  const [volumeUnit, setVolumeUnit] = useState<"litres" | "kg">("litres");

  // H-5: Add farm share dialog
  const [shareBatch, setShareBatch] = useState<MilkBatchResponse | null>(null);
  const [shareFarmId, setShareFarmId] = useState("");
  const [shareTier, setShareTier] = useState<
    "gold" | "silver" | "bronze" | "needs_support" | "not_verified"
  >("not_verified");
  const [shareValue, setShareValue] = useState("");
  const [shareUnit, setShareUnit] = useState<"litres" | "kg" | "percent">(
    "percent"
  );

  // H-5: Bonus run create, calculate, detail
  const [runNumber, setRunNumber] = useState("1");
  const [runStart, setRunStart] = useState("");
  const [runEnd, setRunEnd] = useState("");
  const [calcRunTarget, setCalcRunTarget] = useState<BonusRunResponse | null>(
    null
  );
  const [calcFarmId, setCalcFarmId] = useState("");
  const [calcLitres, setCalcLitres] = useState("");
  const [runDetail, setRunDetail] = useState<BonusRunDetailResponse | null>(null);

  // H-5: Passport & Consent lookup
  const [passportIdInput, setPassportIdInput] = useState("");
  const [passport, setPassport] = useState<
    WelfarePassportResponse | SharedWelfarePassportResponse | null
  >(null);
  const [consentRecipientUserId, setConsentRecipientUserId] = useState("");
  const [consentLabel, setConsentLabel] = useState("");
  const [issuedConsents, setIssuedConsents] = useState<
    PassportConsentResponse[]
  >([]);

  const activeCoopRole =
    cooperativeMemberships.find((m) => m.cooperative_id === selectedCoopId)
      ?.membership_role ?? null;
  const isCoopAdmin = activeCoopRole === "coop_admin";

  const loadCoops = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const res = await veriherdApi.cooperatives.list(
          { limit: 50, offset: 0 },
          signal
        );
        if (signal?.aborted) return;
        setCoops(res.items);
        if (res.items.length > 0 && !selectedCoopId) {
          setSelectedCoopId(res.items[0].id);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(
          err instanceof ApiError ? err.detail : "Failed to load cooperatives."
        );
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [selectedCoopId]
  );

  const loadCoopData = useCallback(
    async (coopId: string, signal?: AbortSignal) => {
      if (!coopId) return;
      try {
        const [bRes, rRes] = await Promise.all([
          veriherdApi.traceability.listMilkBatches(
            coopId,
            { limit: 50, offset: 0 },
            signal
          ),
          veriherdApi.traceability.listBonusRuns(
            coopId,
            { limit: 50, offset: 0 },
            signal
          ),
        ]);
        if (signal?.aborted) return;
        setBatches(bRes.items);
        setBonusRuns(rRes.items);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        toast.error(
          err instanceof ApiError
            ? err.detail
            : "Failed to load cooperative traceability."
        );
      }
    },
    []
  );

  useEffect(() => {
    const ac = new AbortController();
    void loadCoops(ac.signal);
    return () => ac.abort();
  }, [loadCoops]);

  useEffect(() => {
    setBatches([]);
    setBonusRuns([]);
    setRunDetail(null);
    if (!selectedCoopId) return;
    const ac = new AbortController();
    void loadCoopData(selectedCoopId, ac.signal);
    return () => ac.abort();
  }, [loadCoopData, selectedCoopId]);

  useEffect(() => {
    if (farmMemberships.length > 0 && !shareFarmId) {
      setShareFarmId(farmMemberships[0].farm_id);
      setCalcFarmId(farmMemberships[0].farm_id);
    }
  }, [farmMemberships, shareFarmId]);

  const handleCreateBatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCoopId) return;
    try {
      await veriherdApi.traceability.createMilkBatch(selectedCoopId, {
        batch_code: batchCode.trim(),
        collection_period_start: new Date(periodStart).toISOString(),
        collection_period_end: new Date(periodEnd).toISOString(),
        total_volume: Number(totalVolume),
        volume_unit: volumeUnit,
      });
      toast.success("Milk batch created (draft)");
      setBatchCode("");
      setTotalVolume("");
      await loadCoopData(selectedCoopId);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to create milk batch."
      );
    }
  };

  const handleAddShare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!shareBatch || !shareFarmId.trim() || !shareValue) return;
    try {
      const created = await veriherdApi.traceability.addBatchFarmShare(
        shareBatch.id,
        {
          farm_id: shareFarmId.trim(),
          tier_at_collection: shareTier,
          share_value: Number(shareValue),
          share_unit: shareUnit,
        }
      );
      setSharesByBatch((prev) => ({
        ...prev,
        [shareBatch.id]: [...(prev[shareBatch.id] ?? []), created],
      }));
      toast.success("Farm share added to milk batch");
      setShareBatch(null);
      setShareValue("");
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to add farm share."
      );
    }
  };

  const handlePublishBatch = async (batchId: string) => {
    try {
      await veriherdApi.traceability.publishMilkBatch(batchId);
      toast.success("Milk batch published for public QR verification");
      await loadCoopData(selectedCoopId);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to publish milk batch."
      );
    }
  };

  const handleCreateBonusRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCoopId || !runStart || !runEnd) return;
    try {
      await veriherdApi.traceability.createBonusRun(selectedCoopId, {
        period_start: runStart,
        period_end: runEnd,
        run_number: Number(runNumber) || 1,
        currency: "INR",
        bonus_rule_config: {
          gold: "2.00",
          silver: "1.00",
          bronze: "0.50",
          needs_support: "0.00",
          not_verified: "0.00",
        },
      });
      toast.success("Bonus run created (draft)");
      await loadCoopData(selectedCoopId);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to create bonus run."
      );
    }
  };

  const handleCalculateBonusRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!calcRunTarget || !calcFarmId.trim() || !calcLitres) return;
    try {
      const detail = await veriherdApi.traceability.calculateBonusRun(
        calcRunTarget.id,
        {
          lines: [
            {
              farm_id: calcFarmId.trim(),
              litres: Number(calcLitres),
              verification_state: "verified",
            },
          ],
        }
      );
      setRunDetail(detail);
      setCalcRunTarget(null);
      setCalcLitres("");
      toast.success("Bonus run calculated");
      await loadCoopData(selectedCoopId);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to calculate bonus run."
      );
    }
  };

  const handleApproveBonusRun = async (runId: string) => {
    try {
      await veriherdApi.traceability.approveBonusRun(runId, {});
      toast.success("Bonus run approved");
      await loadCoopData(selectedCoopId);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to approve bonus run."
      );
    }
  };

  const handleViewBonusDetail = async (runId: string) => {
    try {
      const detail = await veriherdApi.traceability.getBonusRunDetail(runId);
      setRunDetail(detail);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to load bonus detail."
      );
    }
  };

  const handleLookupPassport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!passportIdInput.trim()) return;
    try {
      const res = await veriherdApi.passports.getPassport(
        passportIdInput.trim()
      );
      setPassport(res);
      toast.success("Passport loaded");
    } catch (err) {
      setPassport(null);
      toast.error(
        err instanceof ApiError ? err.detail : "Passport not found or inaccessible."
      );
    }
  };

  const handleGrantConsent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!passport || !consentRecipientUserId.trim()) return;
    try {
      const consent = await veriherdApi.passports.grantConsent(passport.id, {
        recipient_user_id: consentRecipientUserId.trim(),
        recipient_label: consentLabel.trim() || null,
        shared_scope: { summary_only: true },
      });
      setIssuedConsents((prev) => [consent, ...prev]);
      setConsentRecipientUserId("");
      setConsentLabel("");
      toast.success("Passport consent granted");
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to grant passport consent."
      );
    }
  };

  const handleRevokeConsent = async (consentId: string) => {
    try {
      const revoked = await veriherdApi.passports.revokeConsent(consentId, {
        reason: "Revoked by farm owner",
      });
      setIssuedConsents((prev) =>
        prev.map((c) => (c.id === consentId ? revoked : c))
      );
      toast.success("Passport consent revoked");
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : "Failed to revoke consent."
      );
    }
  };

  if (loading && coops.length === 0)
    return <LoadingState label="Loading cooperative traceability..." />;
  if (error)
    return <ErrorState message={error} onRetry={() => void loadCoops()} />;

  return (
    <div className="space-y-4">
      <Card className="border-border bg-white">
        <CardContent className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-charcoal flex items-center gap-2">
              <QrCode className="h-4 w-4 text-forest" />
              Cooperative Milk Batches, Bonus Runs &amp; Passports
            </h2>
            <p className="text-xs text-muted-foreground">
              Public QR links expose published batch tier aggregates only (zero farmer PII).
            </p>
          </div>
          {coops.length > 0 ? (
            <Select value={selectedCoopId} onValueChange={setSelectedCoopId}>
              <SelectTrigger className="w-full sm:w-64 text-xs">
                <SelectValue placeholder="Select cooperative" />
              </SelectTrigger>
              <SelectContent>
                {coops.map((c) => (
                  <SelectItem key={c.id} value={c.id}>
                    {c.name} ({c.code})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : (
            <span className="text-xs text-muted-foreground">
              No cooperative membership
            </span>
          )}
        </CardContent>
      </Card>

      <Tabs defaultValue="batches">
        <TabsList>
          <TabsTrigger value="batches">
            Milk Batches ({batches.length})
          </TabsTrigger>
          <TabsTrigger value="bonuses">
            Bonus Runs ({bonusRuns.length})
          </TabsTrigger>
          <TabsTrigger value="passports">Passports &amp; Consents</TabsTrigger>
        </TabsList>

        <TabsContent
          value="batches"
          className="pt-3 grid grid-cols-1 gap-4 lg:grid-cols-3"
        >
          {!selectedCoopId ? (
            <p className="text-xs text-muted-foreground col-span-3">
              Select a cooperative to view milk batches.
            </p>
          ) : (
            <>
              {isCoopAdmin && (
                <Card className="border-border bg-white">
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm flex items-center gap-1.5">
                      <Plus className="h-4 w-4 text-forest" />
                      Create Milk Batch
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <form onSubmit={handleCreateBatch} className="space-y-2.5">
                      <div className="space-y-1">
                        <Label className="text-xs">Batch Code *</Label>
                        <Input
                          required
                          value={batchCode}
                          onChange={(e) => setBatchCode(e.target.value)}
                          placeholder="BATCH-2026-01"
                        />
                      </div>
                      <div className="space-y-1">
                        <Label className="text-xs">Period Start *</Label>
                        <Input
                          type="datetime-local"
                          required
                          value={periodStart}
                          onChange={(e) => setPeriodStart(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label className="text-xs">Period End *</Label>
                        <Input
                          type="datetime-local"
                          required
                          value={periodEnd}
                          onChange={(e) => setPeriodEnd(e.target.value)}
                        />
                      </div>
                      <div className="grid grid-cols-2 gap-2">
                        <div className="space-y-1">
                          <Label className="text-xs">Total Volume *</Label>
                          <Input
                            type="number"
                            step="0.01"
                            required
                            value={totalVolume}
                            onChange={(e) => setTotalVolume(e.target.value)}
                          />
                        </div>
                        <div className="space-y-1">
                          <Label className="text-xs">Unit</Label>
                          <Select
                            value={volumeUnit}
                            onValueChange={(v) =>
                              setVolumeUnit(v as typeof volumeUnit)
                            }
                          >
                            <SelectTrigger className="text-xs">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectItem value="litres">litres</SelectItem>
                              <SelectItem value="kg">kg</SelectItem>
                            </SelectContent>
                          </Select>
                        </div>
                      </div>
                      <Button
                        type="submit"
                        size="sm"
                        className="w-full bg-forest text-white"
                      >
                        Create Draft Batch
                      </Button>
                    </form>
                  </CardContent>
                </Card>
              )}

              <Card
                className={`border-border bg-white ${
                  isCoopAdmin ? "lg:col-span-2" : "lg:col-span-3"
                }`}
              >
                <CardContent className="p-4 space-y-3">
                  {batches.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      No milk batches recorded.
                    </p>
                  ) : (
                    batches.map((b) => {
                      const batchShares = sharesByBatch[b.id] ?? [];
                      const canPublishNow = batchShares.length > 0;
                      return (
                        <div
                          key={b.id}
                          className="rounded-md border border-border p-3 space-y-2 text-xs"
                        >
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                            <div className="space-y-1">
                              <div className="flex items-center gap-2">
                                <span className="font-semibold text-charcoal">
                                  {b.batch_code}
                                </span>
                                <Badge variant="outline" className="capitalize">
                                  {b.status}
                                </Badge>
                              </div>
                              <p className="text-muted-foreground">
                                Volume: {b.total_volume} {b.volume_unit} · QR Code:{" "}
                                <code className="font-mono">
                                  {b.public_qr_code}
                                </code>
                              </p>
                            </div>
                            <div className="flex flex-wrap items-center gap-2">
                              {b.status === "published" && (
                                <>
                                  <QRCodeSVG value={b.public_qr_code} size={44} />
                                  <Button
                                    asChild
                                    size="sm"
                                    variant="outline"
                                    className="h-7 text-xs"
                                  >
                                    <Link
                                      href={`/traceability/${encodeURIComponent(
                                        b.public_qr_code
                                      )}`}
                                    >
                                      Public View{" "}
                                      <ExternalLink className="h-3 w-3 ml-1" />
                                    </Link>
                                  </Button>
                                </>
                              )}
                              {isCoopAdmin && b.status === "draft" && (
                                <>
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    className="h-7 text-xs"
                                    onClick={() => {
                                      setShareBatch(b);
                                      setShareUnit("percent");
                                    }}
                                  >
                                    + Farm Share
                                  </Button>
                                  <Button
                                    size="sm"
                                    className="bg-forest text-white h-7 text-xs"
                                    disabled={!canPublishNow}
                                    title={
                                      canPublishNow
                                        ? "Publish batch"
                                        : "Add at least one farm share before publishing"
                                    }
                                    onClick={() => void handlePublishBatch(b.id)}
                                  >
                                    <CheckCircle2 className="h-3.5 w-3.5 mr-1" />{" "}
                                    Publish
                                  </Button>
                                </>
                              )}
                            </div>
                          </div>

                          {batchShares.length > 0 && (
                            <div className="pl-3 border-l-2 border-forest space-y-1">
                              {batchShares.map((s) => (
                                <p
                                  key={s.id}
                                  className="text-[11px] text-muted-foreground"
                                >
                                  Farm {s.farm_id.slice(0, 8)} ·{" "}
                                  {s.tier_at_collection} · {s.share_value}{" "}
                                  {s.share_unit}
                                </p>
                              ))}
                            </div>
                          )}
                        </div>
                      );
                    })
                  )}
                </CardContent>
              </Card>
            </>
          )}
        </TabsContent>

        <TabsContent
          value="bonuses"
          className="pt-3 grid grid-cols-1 gap-4 lg:grid-cols-3"
        >
          {!selectedCoopId ? (
            <p className="text-xs text-muted-foreground col-span-3">
              Select a cooperative to view bonus runs.
            </p>
          ) : (
            <>
              {isCoopAdmin && (
                <Card className="border-border bg-white">
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm flex items-center gap-1.5">
                      <Plus className="h-4 w-4 text-forest" />
                      Create Bonus Run
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <form
                      onSubmit={handleCreateBonusRun}
                      className="space-y-2.5 text-xs"
                    >
                      <div className="space-y-1">
                        <Label className="text-xs">Run Number *</Label>
                        <Input
                          type="number"
                          min="1"
                          required
                          value={runNumber}
                          onChange={(e) => setRunNumber(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label className="text-xs">Period Start *</Label>
                        <Input
                          type="date"
                          required
                          value={runStart}
                          onChange={(e) => setRunStart(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label className="text-xs">Period End *</Label>
                        <Input
                          type="date"
                          required
                          value={runEnd}
                          onChange={(e) => setRunEnd(e.target.value)}
                        />
                      </div>
                      <Button
                        type="submit"
                        size="sm"
                        className="w-full bg-forest text-white"
                      >
                        Create Bonus Run
                      </Button>
                    </form>
                  </CardContent>
                </Card>
              )}

              <Card
                className={`border-border bg-white ${
                  isCoopAdmin ? "lg:col-span-2" : "lg:col-span-3"
                }`}
              >
                <CardContent className="p-4 space-y-2.5">
                  {bonusRuns.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      No cooperative bonus runs recorded.
                    </p>
                  ) : (
                    bonusRuns.map((r) => (
                      <div
                        key={r.id}
                        className="rounded-md border border-border p-3 text-xs flex flex-wrap justify-between items-center gap-2"
                      >
                        <div>
                          <p className="font-medium">
                            Run #{r.run_number} ({r.period_start} →{" "}
                            {r.period_end})
                          </p>
                          <p className="text-muted-foreground">
                            Total: {r.total_amount} {r.currency}
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <Badge variant="outline" className="capitalize">
                            {r.status}
                          </Badge>
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-7 text-xs"
                            onClick={() => void handleViewBonusDetail(r.id)}
                          >
                            Details
                          </Button>
                          {isCoopAdmin && r.status === "draft" && (
                            <Button
                              size="sm"
                              variant="outline"
                              className="h-7 text-xs"
                              onClick={() => setCalcRunTarget(r)}
                            >
                              <Calculator className="h-3 w-3 mr-1" /> Calculate
                            </Button>
                          )}
                          {isCoopAdmin &&
                            (r.status === "calculated" ||
                              r.status === "pending_approval") && (
                              <Button
                                size="sm"
                                className="h-7 text-xs bg-forest text-white"
                                onClick={() => void handleApproveBonusRun(r.id)}
                              >
                                Approve
                              </Button>
                            )}
                        </div>
                      </div>
                    ))
                  )}

                  {runDetail && (
                    <div className="rounded-md border border-forest/30 bg-sage-soft/30 p-3 text-xs space-y-1.5 mt-3">
                      <p className="font-semibold">
                        Run #{runDetail.run.run_number} Lines (
                        {runDetail.lines.length})
                      </p>
                      {runDetail.lines.map((line) => (
                        <div
                          key={line.id}
                          className="flex justify-between border-b border-border/60 py-1"
                        >
                          <span className="font-mono text-[11px]">
                            Farm {line.farm_id.slice(0, 8)} ({line.eligible_tier})
                          </span>
                          <span>
                            {line.litres} L × {line.rate_per_litre} ={" "}
                            <strong>{line.amount}</strong> ({line.verification_state})
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            </>
          )}
        </TabsContent>

        <TabsContent value="passports" className="pt-3 space-y-4">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <FileCheck2 className="h-4 w-4 text-forest" />
                Digital Welfare Passport &amp; Consent Lookup
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <form onSubmit={handleLookupPassport} className="flex gap-2">
                <Input
                  required
                  value={passportIdInput}
                  onChange={(e) => setPassportIdInput(e.target.value)}
                  placeholder="Enter Passport UUID..."
                  className="font-mono text-xs"
                />
                <Button type="submit" size="sm" className="bg-forest text-white">
                  Load Passport
                </Button>
              </form>

              {passport && (
                <div className="rounded-md border border-border p-3 space-y-3 bg-warm/40">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">
                      Passport {passport.passport_code}
                    </span>
                    <Badge variant="outline">{passport.status}</Badge>
                  </div>
                  <p className="text-muted-foreground">
                    Generated: {new Date(passport.generated_at).toLocaleString()}
                  </p>

                  {"farm_id" in passport && (
                    <form
                      onSubmit={handleGrantConsent}
                      className="space-y-2 pt-2 border-t border-border"
                    >
                      <p className="font-semibold">
                        Grant Consent (Owning Farm Owner Only)
                      </p>
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                        <Input
                          required
                          value={consentRecipientUserId}
                          onChange={(e) =>
                            setConsentRecipientUserId(e.target.value)
                          }
                          placeholder="Recipient User UUID"
                          className="font-mono text-xs"
                        />
                        <Input
                          value={consentLabel}
                          onChange={(e) => setConsentLabel(e.target.value)}
                          placeholder="Recipient label (optional)"
                          className="text-xs"
                        />
                        <Button
                          type="submit"
                          size="sm"
                          variant="outline"
                          className="text-xs"
                        >
                          Grant Summary Consent
                        </Button>
                      </div>
                    </form>
                  )}

                  {issuedConsents.length > 0 && (
                    <div className="space-y-1.5 pt-2 border-t border-border">
                      <p className="font-semibold">Issued Consents</p>
                      {issuedConsents.map((c) => (
                        <div
                          key={c.id}
                          className="flex justify-between items-center rounded border border-border bg-white px-2.5 py-1.5"
                        >
                          <span>
                            {c.recipient_label || c.recipient_user_id} ·{" "}
                            {c.status}
                          </span>
                          {c.status === "active" && (
                            <Button
                              size="sm"
                              variant="outline"
                              className="h-6 text-[11px] text-red-muted"
                              onClick={() => void handleRevokeConsent(c.id)}
                            >
                              <ShieldAlert className="h-3 w-3 mr-1" /> Revoke
                            </Button>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      {/* Add Farm Share Dialog */}
      <Dialog
        open={shareBatch !== null}
        onOpenChange={(o) => {
          if (!o) setShareBatch(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              Add Farm Share — {shareBatch?.batch_code}
            </DialogTitle>
          </DialogHeader>
          <form onSubmit={handleAddShare} className="space-y-3 text-xs">
            <div className="space-y-1">
              <Label>Farm UUID *</Label>
              <Input
                required
                value={shareFarmId}
                onChange={(e) => setShareFarmId(e.target.value)}
                className="font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <Label>Tier at Collection *</Label>
              <Select
                value={shareTier}
                onValueChange={(v) => setShareTier(v as typeof shareTier)}
              >
                <SelectTrigger className="text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="gold">gold</SelectItem>
                  <SelectItem value="silver">silver</SelectItem>
                  <SelectItem value="bronze">bronze</SelectItem>
                  <SelectItem value="needs_support">needs_support</SelectItem>
                  <SelectItem value="not_verified">not_verified</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div className="space-y-1">
                <Label>Share Value *</Label>
                <Input
                  type="number"
                  step="0.01"
                  required
                  value={shareValue}
                  onChange={(e) => setShareValue(e.target.value)}
                  placeholder="100 for 100%"
                />
              </div>
              <div className="space-y-1">
                <Label>Share Unit *</Label>
                <Select
                  value={shareUnit}
                  onValueChange={(v) => setShareUnit(v as typeof shareUnit)}
                >
                  <SelectTrigger className="text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="percent">percent</SelectItem>
                    <SelectItem value="litres">litres</SelectItem>
                    <SelectItem value="kg">kg</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setShareBatch(null)}
              >
                Cancel
              </Button>
              <Button type="submit" className="bg-forest text-white">
                Add Share
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Calculate Bonus Run Dialog */}
      <Dialog
        open={calcRunTarget !== null}
        onOpenChange={(o) => {
          if (!o) setCalcRunTarget(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              Calculate Bonus Run #{calcRunTarget?.run_number}
            </DialogTitle>
          </DialogHeader>
          <form onSubmit={handleCalculateBonusRun} className="space-y-3 text-xs">
            <div className="space-y-1">
              <Label>Farm UUID *</Label>
              <Input
                required
                value={calcFarmId}
                onChange={(e) => setCalcFarmId(e.target.value)}
                className="font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <Label>Verified Litres *</Label>
              <Input
                type="number"
                step="0.01"
                required
                value={calcLitres}
                onChange={(e) => setCalcLitres(e.target.value)}
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setCalcRunTarget(null)}
              >
                Cancel
              </Button>
              <Button type="submit" className="bg-forest text-white">
                Calculate
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
