"use client";

import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  Bell,
  CheckCircle2,
  Download,
  FileUp,
  RefreshCw,
  Stethoscope,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";
import {
  formatDate,
  formatDynamicStatusLabel,
  useLanguage,
  useTranslations,
} from "@/i18n";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type {
  DrugDeclarationResponse,
  FollowupResponse,
  MediaFileCreate,
  MediaFileResponse,
  RecoveryCaseResponse,
  ReminderJobResponse,
} from "@/types/api";

type MediaPurpose = MediaFileCreate["purpose"];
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
import {
  EmptyFarmState,
  ErrorState,
  LoadingState,
  PermissionNotice,
} from "@/components/shared/state-views";

function RecoveryWorkspaceInner() {
  const t = useTranslations();
  const tRef = useRef(t);
  useEffect(() => {
    tRef.current = t;
  }, [t]);
  const { language } = useLanguage();
  const searchParams = useSearchParams();

  const formatCaseStatus = (status: RecoveryCaseResponse["status"]) => {
    switch (status) {
      case "planned":
        return t.recovery.planned;
      case "completed":
        return t.reports.caseStatusCompleted;
      case "overdue":
        return t.reports.caseStatusOverdue;
      case "not_verified":
        return t.recovery.notVerified;
      default:
        return status;
    }
  };

  const formatFollowupStatus = (status: FollowupResponse["status"]) => {
    switch (status) {
      case "planned":
        return t.recovery.planned;
      case "completed":
        return t.reports.caseStatusCompleted;
      case "overdue":
        return t.reports.caseStatusOverdue;
      case "not_verified":
        return t.recovery.notVerified;
      case "cancelled":
        return t.recovery.statusCancelled;
      default:
        return status;
    }
  };

  const formatReminderStatus = (status: ReminderJobResponse["status"]) => {
    switch (status) {
      case "pending":
        return t.recovery.statusPending;
      case "dispatched":
        return t.recovery.statusDispatched;
      case "acknowledged":
        return t.recovery.statusAcknowledged;
      case "cancelled":
        return t.recovery.statusCancelled;
      case "failed":
        return t.recovery.statusFailed;
      default:
        return status;
    }
  };
  const initialTab = searchParams.get("tab") || "cases";
  const { selectedFarmId, selectedFarmRole } = useAuth();

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<
    { kind: "api"; detail: string } | { kind: "loadRecovery" } | null
  >(null);
  const errorMessage =
    error === null
      ? null
      : error.kind === "api"
      ? error.detail
      : t.recovery.failedToLoadRecovery;
  const [cases, setCases] = useState<RecoveryCaseResponse[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("");
  const [followups, setFollowups] = useState<FollowupResponse[]>([]);
  const [reminders, setReminders] = useState<ReminderJobResponse[]>([]);
  const [declarations, setDeclarations] = useState<DrugDeclarationResponse[]>([]);

  // Followup form
  const [dueAt, setDueAt] = useState("");
  const [fuNotes, setFuNotes] = useState("");

  // Drug declaration form
  const [declType, setDeclType] = useState<
    "intervention_drug_record" | "zero_oxytocin_pledge" | "withdrawal_notice" | "other"
  >("zero_oxytocin_pledge");
  const [drugName, setDrugName] = useState("");
  const [statementText, setStatementText] = useState("");

  // Private media upload & lookup state (M-3)
  const [mediaPurpose, setMediaPurpose] = useState<MediaPurpose>("followup_evidence");
  const [mediaFile, setMediaFile] = useState<File | null>(null);
  const [uploadingMedia, setUploadingMedia] = useState(false);
  const [uploadedMedia, setUploadedMedia] = useState<MediaFileResponse[]>([]);
  const [lookupMediaId, setLookupMediaId] = useState("");

  // M-3: Update recovery case dialog
  const [editCase, setEditCase] = useState<RecoveryCaseResponse | null>(null);
  const [editDueDate, setEditDueDate] = useState("");
  const [editCaseStatus, setEditCaseStatus] = useState<"planned" | "not_verified">("planned");

  const canWrite =
    selectedFarmRole === "owner" ||
    selectedFarmRole === "farmer" ||
    selectedFarmRole === "veterinarian";
  const isVet = selectedFarmRole === "veterinarian";
  const canAck = selectedFarmRole === "owner" || selectedFarmRole === "veterinarian";

  // H-1: Clear farm-scoped selection & dependent state on farm switch
  useEffect(() => {
    setCases([]);
    setSelectedCaseId("");
    setFollowups([]);
    setReminders([]);
    setDeclarations([]);
    setUploadedMedia([]);
    setLookupMediaId("");
    setEditCase(null);
    setDueAt("");
    setFuNotes("");
    setDrugName("");
    setStatementText("");
    setMediaFile(null);
    setError(null);
  }, [selectedFarmId]);

  const loadRecovery = useCallback(async (signal?: AbortSignal) => {
    if (!selectedFarmId) return;
    setLoading(true);
    setError(null);
    try {
      const [cRes, rRes, dRes] = await Promise.all([
        vatasaraApi.recovery.listFarmCases(selectedFarmId, { limit: 50, offset: 0 }, signal),
        vatasaraApi.recovery.listReminders(selectedFarmId, { limit: 50, offset: 0 }, signal),
        vatasaraApi.interventions.listDrugDeclarations(selectedFarmId, { limit: 50, offset: 0 }, signal),
      ]);
      if (signal?.aborted) return;
      setCases(cRes.items);
      setReminders(rRes.items);
      setDeclarations(dRes.items);
      setSelectedCaseId((prev) =>
        prev && cRes.items.some((c) => c.id === prev)
          ? prev
          : cRes.items[0]?.id ?? ""
      );
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setError(
        err instanceof ApiError
          ? { kind: "api", detail: err.detail }
          : { kind: "loadRecovery" }
      );
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [selectedFarmId]);

  const loadFollowups = useCallback(async (caseId: string, signal?: AbortSignal) => {
    if (!caseId) return;
    try {
      const res = await vatasaraApi.recovery.listFollowups(caseId, { limit: 50, offset: 0 }, signal);
      if (!signal?.aborted) setFollowups(res.items);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      toast.error(err instanceof ApiError ? err.detail : tRef.current.recovery.failedToLoadFollowups);
    }
  }, []);

  useEffect(() => {
    const ac = new AbortController();
    void loadRecovery(ac.signal);
    return () => ac.abort();
  }, [loadRecovery]);

  useEffect(() => {
    if (!selectedCaseId) return;
    const ac = new AbortController();
    void loadFollowups(selectedCaseId, ac.signal);
    return () => ac.abort();
  }, [loadFollowups, selectedCaseId]);

  const handleCloseCase = async (c: RecoveryCaseResponse) => {
    try {
      await vatasaraApi.recovery.closeCase(c.id, { version: c.version });
      toast.success(t.recovery.caseClosed);
      await loadRecovery();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.failedToCloseCase);
    }
  };

  const handleScheduleFollowup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCaseId || !dueAt) return;
    try {
      await vatasaraApi.recovery.scheduleFollowup(selectedCaseId, {
        due_at: new Date(dueAt).toISOString(),
        notes: fuNotes.trim() || null,
      });
      toast.success(t.recovery.followupScheduled);
      setFuNotes("");
      await loadFollowups(selectedCaseId);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.failedToScheduleFollowup);
    }
  };

  const handleCompleteFollowup = async (f: FollowupResponse) => {
    try {
      await vatasaraApi.recovery.completeFollowup(f.id, {
        version: f.version,
        completed_at: new Date().toISOString(),
      });
      toast.success(t.recovery.followupCompleted);
      await loadFollowups(selectedCaseId);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.failedToCompleteFollowup);
    }
  };

  const handleVerifyFollowup = async (f: FollowupResponse) => {
    try {
      await vatasaraApi.recovery.verifyFollowup(f.id, {
        version: f.version,
      });
      toast.success(t.recovery.followupVerified);
      await loadFollowups(selectedCaseId);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.failedToVerifyFollowup);
    }
  };

  const handleCancelFollowup = async (f: FollowupResponse) => {
    if (typeof window !== "undefined" && !window.confirm(t.recovery.cancelFollowupConfirm)) {
      return;
    }
    try {
      await vatasaraApi.recovery.cancelFollowup(f.id, {
        version: f.version,
        reason: "Cancelled by farm user",
      });
      toast.success(t.recovery.followupCancelled);
      await loadFollowups(selectedCaseId);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.failedToCancelFollowup);
    }
  };

  const handleUpdateCase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editCase) return;
    try {
      await vatasaraApi.recovery.updateCase(editCase.id, {
        version: editCase.version,
        due_date: editDueDate || null,
        status: editCaseStatus,
      });
      toast.success(t.recovery.caseUpdated);
      setEditCase(null);
      await loadRecovery();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.failedToUpdateCase);
    }
  };

  const handleLookupMedia = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lookupMediaId.trim()) return;
    try {
      const meta = await vatasaraApi.media.getMetadata(lookupMediaId.trim());
      setUploadedMedia((prev) =>
        prev.some((m) => m.id === meta.id) ? prev : [meta, ...prev]
      );
      setLookupMediaId("");
      toast.success(t.recovery.mediaMetadataLoaded);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.mediaNotFound);
    }
  };

  const handleCreateDeclaration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId) return;
    try {
      await vatasaraApi.interventions.createDrugDeclaration(selectedFarmId, {
        declaration_type: declType,
        drug_name: drugName.trim() || null,
        statement_text: statementText.trim() || null,
      });
      toast.success(t.recovery.declarationRecorded);
      setDrugName("");
      setStatementText("");
      await loadRecovery();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.failedToCreateDeclaration);
    }
  };

  const handleVerifyDeclaration = async (id: string, status: "verified" | "flagged") => {
    try {
      await vatasaraApi.interventions.verifyDrugDeclaration(id, {
        verification_status: status,
      });
      toast.success(t.recovery.declarationMarked);
      await loadRecovery();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.failedToVerifyDeclaration);
    }
  };

  const handleMediaUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId || !mediaFile) return;
    setUploadingMedia(true);
    try {
      const meta = await vatasaraApi.media.registerMetadata(selectedFarmId, {
        purpose: mediaPurpose,
        original_filename: mediaFile.name,
        mime_type: mediaFile.type || "application/octet-stream",
        size_bytes: mediaFile.size,
      });
      const signed = await vatasaraApi.media.createUploadUrl(meta.id);
      await vatasaraApi.media.uploadBinaryToSignedUrl(
        signed.signed_url,
        signed.http_method,
        mediaFile
      );
      setUploadedMedia((prev) => [meta, ...prev]);
      setMediaFile(null);
      toast.success(t.recovery.privateMediaUploaded);
    } catch (err) {
      toast.error(
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
          ? err.message
          : t.recovery.mediaUploadFailed
      );
    } finally {
      setUploadingMedia(false);
    }
  };

  const handleDownloadMedia = async (mediaId: string) => {
    try {
      const signed = await vatasaraApi.media.getDownloadUrl(mediaId, 300);
      window.open(signed.signed_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.unableToIssueDownloadUrl);
    }
  };

  const handleDeleteMedia = async (mediaId: string) => {
    try {
      await vatasaraApi.media.delete(mediaId);
      setUploadedMedia((prev) => prev.filter((m) => m.id !== mediaId));
      toast.success(t.recovery.privateMediaDeleted);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.recovery.unableToDeleteMedia);
    }
  };

  if (!selectedFarmId) return <EmptyFarmState />;
  if (loading && cases.length === 0) return <LoadingState label={t.recovery.loadingRecovery} />;

  return (
    <div className="space-y-4">
      {errorMessage && <ErrorState message={errorMessage} onRetry={() => void loadRecovery()} />}

      <Tabs defaultValue={initialTab}>
        <TabsList className="flex-wrap h-auto">
          <TabsTrigger value="cases">{t.recovery.recoveryCases} ({cases.length})</TabsTrigger>
          <TabsTrigger value="reminders">{t.recovery.reminders} ({reminders.length})</TabsTrigger>
          <TabsTrigger value="drugs">{t.recovery.drugDeclarations} ({declarations.length})</TabsTrigger>
          <TabsTrigger value="media">{t.recovery.privateMedia}</TabsTrigger>
        </TabsList>

        <TabsContent value="cases" className="pt-3 grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <Stethoscope className="h-4 w-4 text-forest" />
                {t.recovery.farmRecoveryCases}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {cases.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4">{t.recovery.noCasesRecorded}</p>
              ) : (
                cases.map((c) => (
                  <div
                    key={c.id}
                    onClick={() => setSelectedCaseId(c.id)}
                    className={`cursor-pointer rounded-md border p-3 text-xs space-y-1 transition-colors ${
                      selectedCaseId === c.id ? "border-forest bg-sage-soft/40" : "border-border"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{t.recovery.caseId} {c.id.slice(0, 8)}</span>
                      <Badge variant="outline">{formatCaseStatus(c.status)}</Badge>
                    </div>
                    <p className="text-muted-foreground">
                      {t.recovery.animal}: {c.animal_id.slice(0, 8)} · {t.recovery.opened}: {formatDate(c.opened_at, language)}
                    </p>
                    <div className="flex flex-wrap gap-1.5 mt-1">
                      {canWrite && c.status !== "completed" && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-6 text-[11px]"
                          onClick={(e) => {
                            e.stopPropagation();
                            setEditCase(c);
                            setEditDueDate(c.due_date ?? "");
                            setEditCaseStatus(c.status === "not_verified" ? "not_verified" : "planned");
                          }}
                        >
                          {t.recovery.updateCase}
                        </Button>
                      )}
                      {isVet && c.status !== "completed" && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-6 text-[11px]"
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleCloseCase(c);
                          }}
                        >
                          {t.recovery.closeCaseVet}
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">{t.recovery.followupsCount} ({followups.length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {selectedCaseId && canWrite && (
                <form onSubmit={handleScheduleFollowup} className="space-y-2 border-b border-border pb-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <Input type="datetime-local" required value={dueAt} onChange={(e) => setDueAt(e.target.value)} className="text-xs" />
                    <Input value={fuNotes} onChange={(e) => setFuNotes(e.target.value)} placeholder={t.recovery.followupNotesPlaceholder} className="text-xs" />
                  </div>
                  <Button type="submit" size="sm" className="bg-forest text-white h-7 text-xs">
                    {t.recovery.scheduleFollowup}
                  </Button>
                </form>
              )}

              {followups.length === 0 ? (
                <p className="text-xs text-muted-foreground">{t.recovery.selectCaseToView}</p>
              ) : (
                followups.map((f) => (
                  <div key={f.id} className="rounded-md border border-border p-2.5 text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">{t.recovery.due}: {formatDate(f.due_at, language, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</span>
                      <div className="flex gap-1">
                        <Badge variant="outline" className="text-[10px]">{formatFollowupStatus(f.status)}</Badge>
                        <Badge variant="outline" className="text-[10px]">
                          {f.verified_at ? t.recovery.vetVerified : t.recovery.unverified}
                        </Badge>
                      </div>
                    </div>
                    {f.notes && <p className="text-muted-foreground">{f.notes}</p>}
                    <div className="flex gap-1.5">
                      {canWrite && f.status === "planned" && (
                        <>
                          <Button size="sm" variant="outline" className="h-6 text-[11px]" onClick={() => void handleCompleteFollowup(f)}>
                            {t.recovery.complete}
                          </Button>
                          <Button size="sm" variant="outline" className="h-6 text-[11px] text-red-muted" onClick={() => void handleCancelFollowup(f)}>
                            {t.recovery.cancel}
                          </Button>
                        </>
                      )}
                      {isVet && !f.verified_at && (
                        <Button size="sm" variant="outline" className="h-6 text-[11px]" onClick={() => void handleVerifyFollowup(f)}>
                          {t.recovery.verifyVet}
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="reminders" className="pt-3">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2 flex flex-row items-center justify-between">
              <CardTitle className="text-sm flex items-center gap-2">
                <Bell className="h-4 w-4 text-forest" />
                {t.recovery.farmFollowupReminders}
              </CardTitle>
              {canWrite && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void vatasaraApi.recovery.syncOverdueReminders(selectedFarmId).then(() => loadRecovery())}
                >
                  <RefreshCw className="h-3.5 w-3.5 mr-1.5" />
                  {t.recovery.syncOverdue}
                </Button>
              )}
            </CardHeader>
            <CardContent className="space-y-2">
              {reminders.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4">{t.recovery.noRemindersRecorded}</p>
              ) : (
                reminders.map((r) => (
                  <div key={r.id} className="flex items-center justify-between rounded-md border border-border p-3 text-xs">
                    <div>
                      <p className="font-medium">{formatDynamicStatusLabel(r.reminder_type, t)}</p>
                      <p className="text-muted-foreground">
                        {t.recovery.scheduled}: {formatDate(r.scheduled_for, language, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })} · {t.recovery.status}: {formatReminderStatus(r.status)}
                      </p>
                    </div>
                    {canAck && (r.status === "pending" || r.status === "dispatched") && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 text-xs"
                        onClick={() => void vatasaraApi.recovery.acknowledgeReminder(r.id).then(() => loadRecovery())}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5 mr-1 text-forest" />
                        {t.recovery.acknowledge}
                      </Button>
                    )}
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="drugs" className="pt-3 grid grid-cols-1 gap-4 lg:grid-cols-3">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">{t.recovery.recordDrugDeclaration}</CardTitle>
            </CardHeader>
            <CardContent>
              {!canWrite ? (
                <PermissionNotice requiredRole="owner, farmer, or veterinarian" currentRole={selectedFarmRole} />
              ) : (
                <form onSubmit={handleCreateDeclaration} className="space-y-2.5">
                  <Select value={declType} onValueChange={(v) => setDeclType(v as typeof declType)}>
                    <SelectTrigger className="text-xs"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="zero_oxytocin_pledge">{t.recovery.zeroOxytocinPledge}</SelectItem>
                      <SelectItem value="intervention_drug_record">{t.recovery.interventionDrugRecord}</SelectItem>
                      <SelectItem value="withdrawal_notice">{t.recovery.withdrawalNotice}</SelectItem>
                      <SelectItem value="other">{t.recovery.other}</SelectItem>
                    </SelectContent>
                  </Select>
                  <Input value={drugName} onChange={(e) => setDrugName(e.target.value)} placeholder={t.recovery.drugNameOptional} className="text-xs" />
                  <Input value={statementText} onChange={(e) => setStatementText(e.target.value)} placeholder={t.recovery.declarationStatementPlaceholder} className="text-xs" />
                  <Button type="submit" size="sm" className="w-full bg-forest text-white">{t.recovery.submitDeclaration}</Button>
                </form>
              )}
            </CardContent>
          </Card>

          <Card className="border-border bg-white lg:col-span-2">
            <CardHeader className="pb-2"><CardTitle className="text-sm">{t.recovery.farmDrugDeclarations}</CardTitle></CardHeader>
            <CardContent className="space-y-2">
              {declarations.length === 0 ? (
                <p className="text-xs text-muted-foreground">{t.recovery.noDeclarationsRecorded}</p>
              ) : (
                declarations.map((d) => (
                  <div key={d.id} className="rounded-md border border-border p-3 text-xs flex justify-between items-center gap-2">
                    <div>
                      <p className="font-medium">{formatDynamicStatusLabel(d.declaration_type, t)}</p>
                      <p className="text-muted-foreground">{d.drug_name || d.statement_text || t.recovery.recorded}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant="outline">{formatDynamicStatusLabel(d.verification_status, t)}</Badge>
                      {isVet && d.verification_status === "not_verified" && (
                        <Button size="sm" variant="outline" className="h-6 text-[11px]" onClick={() => void handleVerifyDeclaration(d.id, "verified")}>
                          {t.recovery.verify}
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="media" className="pt-3">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <FileUp className="h-4 w-4 text-forest" />
                {t.recovery.privateEvidenceMedia}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {!canWrite ? (
                <PermissionNotice requiredRole="owner, farmer, or veterinarian" currentRole={selectedFarmRole} />
              ) : (
                <form onSubmit={handleMediaUpload} className="grid grid-cols-1 sm:grid-cols-3 gap-2 items-end">
                  <div className="space-y-1">
                    <Label className="text-xs">{t.recovery.purpose}</Label>
                    <Select value={mediaPurpose} onValueChange={(v) => setMediaPurpose(v as MediaPurpose)}>
                      <SelectTrigger className="text-xs"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="followup_evidence">{t.recovery.followupEvidence}</SelectItem>
                        <SelectItem value="prescription">{t.recovery.prescription}</SelectItem>
                        <SelectItem value="field_check_evidence">{t.recovery.fieldCheckEvidence}</SelectItem>
                        <SelectItem value="calf_handover_photo">{t.recovery.calfHandoverPhoto}</SelectItem>
                        <SelectItem value="calf_survival_photo">{t.recovery.calfSurvivalPhoto}</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label className="text-xs">{t.recovery.fileLabel} (JPEG, PNG, WEBP, PDF ≤ 20 MiB)</Label>
                    <Input
                      type="file"
                      accept="image/jpeg,image/png,image/webp,application/pdf"
                      onChange={(e) => setMediaFile(e.target.files?.[0] ?? null)}
                      className="text-xs"
                    />
                  </div>
                  <Button type="submit" size="sm" className="bg-forest text-white" disabled={!mediaFile || uploadingMedia}>
                    {uploadingMedia ? t.recovery.uploading : t.recovery.uploadPrivateMedia}
                  </Button>
                </form>
              )}

              <form onSubmit={handleLookupMedia} className="flex gap-2 pt-2 border-t border-border">
                <Input
                  value={lookupMediaId}
                  onChange={(e) => setLookupMediaId(e.target.value)}
                  placeholder={t.recovery.lookupMediaPlaceholder}
                  className="font-mono text-xs"
                />
                <Button type="submit" size="sm" variant="outline" className="text-xs shrink-0">
                  {t.recovery.lookupMedia}
                </Button>
              </form>

              {uploadedMedia.length > 0 && (
                <div className="space-y-2 pt-2 border-t border-border">
                  {uploadedMedia.map((m) => (
                    <div key={m.id} className="flex items-center justify-between rounded-md border border-border p-2.5 text-xs">
                      <div>
                        <p className="font-medium">{m.original_filename}</p>
                        <p className="text-[11px] text-muted-foreground font-mono">{m.object_key}</p>
                      </div>
                      <div className="flex gap-1.5">
                        <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => void handleDownloadMedia(m.id)}>
                          <Download className="h-3.5 w-3.5 mr-1" /> {t.recovery.download}
                        </Button>
                        {canWrite && (
                          <Button size="sm" variant="outline" className="h-7 text-xs text-red-muted" onClick={() => void handleDeleteMedia(m.id)}>
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      <Dialog open={editCase !== null} onOpenChange={(o) => { if (!o) setEditCase(null); }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.recovery.updateRecoveryCase}</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleUpdateCase} className="space-y-3 text-xs">
            <div className="space-y-1">
              <Label>{t.recovery.dueDate}</Label>
              <Input type="date" value={editDueDate} onChange={(e) => setEditDueDate(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>{t.recovery.status}</Label>
              <Select value={editCaseStatus} onValueChange={(v) => setEditCaseStatus(v as typeof editCaseStatus)}>
                <SelectTrigger className="text-xs"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="planned">{t.recovery.planned}</SelectItem>
                  <SelectItem value="not_verified">{t.recovery.notVerified}</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setEditCase(null)}>{t.recovery.cancel}</Button>
              <Button type="submit" className="bg-forest text-white">{t.recovery.saveChanges}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default function RecoveryPage() {
  const t = useTranslations();
  return (
    <Suspense fallback={<LoadingState label={t.recovery.loadingRecovery} />}>
      <RecoveryWorkspaceInner />
    </Suspense>
  );
}
