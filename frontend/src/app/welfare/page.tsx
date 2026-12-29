"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ShieldCheck, Calculator, ClipboardCheck, CheckCircle2, Plus } from "lucide-react";
import { toast } from "sonner";
import {
  formatDynamicStatusLabel,
  formatRoleLabel,
  formatWelfarePrincipleLabel,
  useTranslations,
} from "@/i18n";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type {
  FieldCheckResponse,
  WelfareRuleVersionResponse,
  WelfareTierResponse,
} from "@/types/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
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
import {
  EmptyFarmState,
  ErrorState,
  LoadingState,
  PermissionNotice,
} from "@/components/shared/state-views";

export default function WelfarePage() {
  const { selectedFarmId, selectedFarmRole, isPlatformAdmin } = useAuth();
  const t = useTranslations();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<
    { kind: "api"; detail: string } | { kind: "unableToLoad" } | null
  >(null);
  const errorMessage =
    error === null
      ? null
      : error.kind === "api"
      ? error.detail
      : t.stateViews.unableToLoad;
  const [tiers, setTiers] = useState<WelfareTierResponse[]>([]);
  const [rules, setRules] = useState<WelfareRuleVersionResponse[]>([]);
  const [fieldChecks, setFieldChecks] = useState<FieldCheckResponse[]>([]);

  const [ruleId, setRuleId] = useState("");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [reproScore, setReproScore] = useState("");
  const [indicatorInputsJson, setIndicatorInputsJson] = useState("");

  // M-2: Create Rule Version (platform_admin only)
  const [createRuleOpen, setCreateRuleOpen] = useState(false);
  const [newVersionCode, setNewVersionCode] = useState("");
  const [newRuleName, setNewRuleName] = useState("");
  const [activePrinciples, setActivePrinciples] = useState("reproductive_health, calf_care");
  const [deferredPrinciples, setDeferredPrinciples] = useState("feeding, housing");
  const [goldCutoff, setGoldCutoff] = useState("85");
  const [silverCutoff, setSilverCutoff] = useState("70");
  const [bronzeCutoff, setBronzeCutoff] = useState("50");

  const [checkType, setCheckType] = useState<"routine_audit" | "flagged_case_review" | "drug_spot_check" | "calf_adoption_check">("routine_audit");
  const [outcomeStatus, setOutcomeStatus] = useState<"verified" | "needs_followup" | "not_verified" | "escalated">("verified");
  const [findings, setFindings] = useState("");

  const canCalculate = selectedFarmRole === "owner" || selectedFarmRole === "veterinarian";
  const canInspect = selectedFarmRole === "inspector";
  const canViewChecks =
    selectedFarmRole === "owner" ||
    selectedFarmRole === "veterinarian" ||
    selectedFarmRole === "inspector";

  const loadWelfare = useCallback(async (signal?: AbortSignal) => {
    if (!selectedFarmId) return;
    setLoading(true);
    setError(null);
    try {
      const [tRes, rRes] = await Promise.all([
        vatasaraApi.welfare.listFarmTiers(selectedFarmId, { limit: 20, offset: 0 }, signal),
        vatasaraApi.welfare.listRuleVersions({ limit: 20, offset: 0 }, signal),
      ]);
      if (signal?.aborted) return;
      setTiers(tRes.items);
      setRules(rRes.items);
      const approved = rRes.items.find((r) => r.status === "approved");
      if (approved) setRuleId((prev) => prev || approved.id);

      if (canViewChecks) {
        const fcRes = await vatasaraApi.passports.listFieldChecks(
          selectedFarmId,
          { limit: 20, offset: 0 },
          signal
        );
        if (!signal?.aborted) setFieldChecks(fcRes.items);
      } else {
        setFieldChecks([]);
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setError(
        err instanceof ApiError
          ? { kind: "api", detail: err.detail }
          : { kind: "unableToLoad" }
      );
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [canViewChecks, selectedFarmId]);

  useEffect(() => {
    const ac = new AbortController();
    void loadWelfare(ac.signal);
    return () => ac.abort();
  }, [loadWelfare]);

  const handleCalculate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId || !ruleId) return;
    let parsedInputs: Record<string, unknown> | undefined;
    if (indicatorInputsJson.trim()) {
      try {
        const parsed: unknown = JSON.parse(indicatorInputsJson);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          toast.error(t.welfare.invalidIndicatorInputs);
          return;
        }
        parsedInputs = parsed as Record<string, unknown>;
      } catch {
        toast.error(t.welfare.invalidJson);
        return;
      }
    }
    try {
      await vatasaraApi.welfare.calculateTier(selectedFarmId, {
        rule_version_id: ruleId,
        period_start: periodStart,
        period_end: periodEnd,
        reproductive_health_score: reproScore ? Number(reproScore) : null,
        indicator_inputs: parsedInputs,
      });
      toast.success(t.welfare.tierCalculated);
      setIndicatorInputsJson("");
      await loadWelfare();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.welfare.failedToCalculate);
    }
  };

  const handleCreateRuleVersion = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newVersionCode.trim() || !newRuleName.trim()) return;
    const active = activePrinciples
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const deferred = deferredPrinciples
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    try {
      await vatasaraApi.welfare.createRuleVersion({
        version_code: newVersionCode.trim(),
        name: newRuleName.trim(),
        active_principles: active,
        deferred_principles: deferred,
        rule_config: {
          tier_cutoffs: {
            gold: Number(goldCutoff) || 85,
            silver: Number(silverCutoff) || 70,
            bronze: Number(bronzeCutoff) || 50,
          },
        },
      });
      toast.success(t.welfare.ruleCreated);
      setCreateRuleOpen(false);
      setNewVersionCode("");
      setNewRuleName("");
      await loadWelfare();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.welfare.failedToCreate);
    }
  };

  const handleApproveRule = async (id: string) => {
    try {
      await vatasaraApi.welfare.approveRuleVersion(id);
      toast.success(t.welfare.ruleApproved);
      await loadWelfare();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.welfare.failedToApprove);
    }
  };

  const handleCreateFieldCheck = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId) return;
    try {
      await vatasaraApi.passports.createFieldCheck(selectedFarmId, {
        check_type: checkType,
        checked_at: new Date().toISOString(),
        findings: findings.trim(),
        outcome_status: outcomeStatus,
      });
      toast.success(t.welfare.checkRecorded);
      setFindings("");
      await loadWelfare();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.welfare.failedToRecord);
    }
  };

  if (!selectedFarmId) return <EmptyFarmState />;
  if (loading && tiers.length === 0) return <LoadingState label={t.welfare.loadingWelfare} />;

  const approvedRules = rules.filter((r) => r.status === "approved");

  return (
    <div className="space-y-5">
      {errorMessage && <ErrorState message={errorMessage} onRetry={() => void loadWelfare()} />}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Tier Calculation */}
        <Card className="border-border bg-white">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <Calculator className="h-4 w-4 text-forest" />
              {t.welfare.calculateTier}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {!canCalculate ? (
              <PermissionNotice
                requiredRole={`${formatRoleLabel("owner", t)} ${t.welfare.or} ${formatRoleLabel("veterinarian", t)}`}
                currentRole={selectedFarmRole}
              />
            ) : approvedRules.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                {t.welfare.noApprovedRule}
              </p>
            ) : (
              <form onSubmit={handleCalculate} className="space-y-3">
                <div className="space-y-1.5">
                  <Label>{t.welfare.approvedRule}</Label>
                  <Select value={ruleId} onValueChange={setRuleId}>
                    <SelectTrigger className="text-xs"><SelectValue placeholder={t.welfare.selectRule} /></SelectTrigger>
                    <SelectContent>
                      {approvedRules.map((r) => (
                        <SelectItem key={r.id} value={r.id}>
                          {r.version_code} — {r.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div className="space-y-1">
                    <Label>{t.welfare.periodStart}</Label>
                    <Input type="date" required value={periodStart} onChange={(e) => setPeriodStart(e.target.value)} />
                  </div>
                  <div className="space-y-1">
                    <Label>{t.welfare.periodEnd}</Label>
                    <Input type="date" required value={periodEnd} onChange={(e) => setPeriodEnd(e.target.value)} />
                  </div>
                </div>
                <div className="space-y-1">
                  <Label>{t.welfare.reproScore}</Label>
                  <Input
                    type="number"
                    step="0.01"
                    min="0"
                    max="100"
                    value={reproScore}
                    onChange={(e) => setReproScore(e.target.value)}
                    placeholder={t.welfare.reproScorePlaceholder}
                  />
                </div>
                <div className="space-y-1">
                  <Label>{t.welfare.indicatorInputs}</Label>
                  <Textarea
                    value={indicatorInputsJson}
                    onChange={(e) => setIndicatorInputsJson(e.target.value)}
                    placeholder={t.welfare.indicatorPlaceholder}
                    rows={2}
                    className="font-mono text-xs"
                  />
                </div>
                <Button type="submit" size="sm" className="bg-forest text-white">
                  {t.welfare.calculateSnapshot}
                </Button>
              </form>
            )}
          </CardContent>
        </Card>

        {/* Field Checks */}
        <Card className="border-border bg-white">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-2">
              <ClipboardCheck className="h-4 w-4 text-forest" />
              {t.welfare.inspectorChecks}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {canInspect ? (
              <form onSubmit={handleCreateFieldCheck} className="space-y-2.5">
                <div className="grid grid-cols-2 gap-2">
                  <Select value={checkType} onValueChange={(v) => setCheckType(v as typeof checkType)}>
                    <SelectTrigger className="text-xs"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="routine_audit">{t.welfare.routineAudit}</SelectItem>
                      <SelectItem value="flagged_case_review">{t.welfare.flaggedReview}</SelectItem>
                      <SelectItem value="drug_spot_check">{t.welfare.drugCheck}</SelectItem>
                      <SelectItem value="calf_adoption_check">{t.welfare.calfCheck}</SelectItem>
                    </SelectContent>
                  </Select>
                  <Select value={outcomeStatus} onValueChange={(v) => setOutcomeStatus(v as typeof outcomeStatus)}>
                    <SelectTrigger className="text-xs"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="verified">{t.welfare.verified}</SelectItem>
                      <SelectItem value="needs_followup">{t.welfare.needsFollowup}</SelectItem>
                      <SelectItem value="not_verified">{t.welfare.notVerified}</SelectItem>
                      <SelectItem value="escalated">{t.welfare.escalated}</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <Textarea
                  required
                  value={findings}
                  onChange={(e) => setFindings(e.target.value)}
                  placeholder={t.welfare.findingsPlaceholder}
                  rows={2}
                />
                <Button type="submit" size="sm" className="bg-forest text-white">
                  {t.welfare.recordFieldCheck}
                </Button>
              </form>
            ) : (
              <PermissionNotice
                requiredRole={formatRoleLabel("inspector", t)}
                currentRole={selectedFarmRole}
              />
            )}

            {canViewChecks && (
              <div className="space-y-1.5 pt-2 border-t border-border">
                {fieldChecks.length === 0 ? (
                  <p className="text-xs text-muted-foreground">{t.welfare.noFieldChecks}</p>
                ) : (
                  fieldChecks.slice(0, 5).map((fc) => (
                    <div key={fc.id} className="text-xs border border-border rounded p-2 flex justify-between gap-2">
                      <div>
                        <span className="font-medium">{formatDynamicStatusLabel(fc.check_type, t)}</span>
                        <p className="text-muted-foreground">{fc.findings}</p>
                      </div>
                      <Badge variant="outline" className="text-[10px] h-fit">{formatDynamicStatusLabel(fc.outcome_status, t)}</Badge>
                    </div>
                  ))
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Tier History */}
      <Card className="border-border bg-white">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-forest" />
            {t.welfare.tierHistory} ({tiers.length})
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {tiers.length === 0 ? (
            <p className="text-xs text-muted-foreground py-4">
              {t.welfare.noTierHistory}
            </p>
          ) : (
            tiers.map((tierItem) => (
              <div key={tierItem.id} className="rounded-md border border-border p-3 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-semibold capitalize text-charcoal">
                    {t.welfare.tier}: {formatDynamicStatusLabel(tierItem.tier, t)}
                  </span>
                  <span className="text-muted-foreground">
                    {tierItem.period_start} → {tierItem.period_end}
                  </span>
                </div>
                <p className="text-muted-foreground">
                  {t.welfare.confidence}: {tierItem.confidence_score ?? t.dashboard.notRecorded} · {t.welfare.criticalFloorBreached}:{" "}
                  {tierItem.critical_floor_breached ? t.welfare.yes : t.welfare.no}
                </p>
                {tierItem.reasons.length > 0 && (
                  <p className="text-charcoal/80">{t.welfare.reasons}: {tierItem.reasons.join("; ")}</p>
                )}
              </div>
            ))
          )}
        </CardContent>
      </Card>

      {/* Platform Admin Rules */}
      <Card className="border-border bg-white">
        <CardHeader className="pb-2 flex flex-row items-center justify-between">
          <CardTitle className="text-sm">{t.welfare.ruleVersions}</CardTitle>
          {isPlatformAdmin && (
            <Button
              size="sm"
              className="bg-forest text-white h-7 text-xs"
              onClick={() => setCreateRuleOpen(true)}
            >
              <Plus className="h-3.5 w-3.5 mr-1" />
              {t.welfare.createRuleVersion}
            </Button>
          )}
        </CardHeader>
        <CardContent className="space-y-2">
          {rules.map((r) => (
            <div key={r.id} className="flex items-center justify-between rounded-md border border-border p-2.5 text-xs">
              <div>
                <span className="font-medium">{r.version_code} — {r.name}</span>
                <p className="text-[11px] text-muted-foreground">
                  {t.welfare.active}:{" "}
                  {r.active_principles.map((p) => formatWelfarePrincipleLabel(p, t)).join(", ")} ·{" "}
                  {t.welfare.deferred}:{" "}
                  {r.deferred_principles.map((p) => formatWelfarePrincipleLabel(p, t)).join(", ")}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="outline" className="capitalize">{r.status === 'draft' ? t.welfare.draft : t.welfare.approved}</Badge>
                {isPlatformAdmin && r.status === "draft" && (
                  <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => void handleApproveRule(r.id)}>
                    <CheckCircle2 className="h-3.5 w-3.5 mr-1 text-forest" />
                    {t.welfare.approve}
                  </Button>
                )}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <Dialog open={createRuleOpen} onOpenChange={setCreateRuleOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.welfare.createRuleVersion} ({t.settings.rolePlatformAdmin})</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleCreateRuleVersion} className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-2">
              <div className="space-y-1">
                <Label>{t.welfare.versionCode}</Label>
                <Input required value={newVersionCode} onChange={(e) => setNewVersionCode(e.target.value)} placeholder="v2" />
              </div>
              <div className="space-y-1">
                <Label>{t.welfare.ruleName}</Label>
                <Input required value={newRuleName} onChange={(e) => setNewRuleName(e.target.value)} placeholder={t.welfare.ruleNamePlaceholder} />
              </div>
            </div>
            <div className="space-y-1">
              <Label>{t.welfare.activePrinciples}</Label>
              <Input required value={activePrinciples} onChange={(e) => setActivePrinciples(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>{t.welfare.deferredPrinciples}</Label>
              <Input value={deferredPrinciples} onChange={(e) => setDeferredPrinciples(e.target.value)} />
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div className="space-y-1">
                <Label>{t.welfare.goldCutoff}</Label>
                <Input type="number" value={goldCutoff} onChange={(e) => setGoldCutoff(e.target.value)} />
              </div>
              <div className="space-y-1">
                <Label>{t.welfare.silverCutoff}</Label>
                <Input type="number" value={silverCutoff} onChange={(e) => setSilverCutoff(e.target.value)} />
              </div>
              <div className="space-y-1">
                <Label>{t.welfare.bronzeCutoff}</Label>
                <Input type="number" value={bronzeCutoff} onChange={(e) => setBronzeCutoff(e.target.value)} />
              </div>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setCreateRuleOpen(false)}>{t.common.cancel}</Button>
              <Button type="submit" className="bg-forest text-white">{t.welfare.createDraftRule}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
