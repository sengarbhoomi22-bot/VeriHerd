"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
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
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { veriherdApi } from "@/services/veriherd-api";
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
  const searchParams = useSearchParams();
  const initialTab = searchParams.get("tab") || "cases";
  const { selectedFarmId, selectedFarmRole } = useAuth();

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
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
        veriherdApi.recovery.listFarmCases(selectedFarmId, { limit: 50, offset: 0 }, signal),
        veriherdApi.recovery.listReminders(selectedFarmId, { limit: 50, offset: 0 }, signal),
        veriherdApi.interventions.listDrugDeclarations(selectedFarmId, { limit: 50, offset: 0 }, signal),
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
      setError(err instanceof ApiError ? err.detail : "Failed to load recovery workspace.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [selectedFarmId]);

  const loadFollowups = useCallback(async (caseId: string, signal?: AbortSignal) => {
    if (!caseId) return;
    try {
      const res = await veriherdApi.recovery.listFollowups(caseId, { limit: 50, offset: 0 }, signal);
      if (!signal?.aborted) setFollowups(res.items);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      toast.error(err instanceof ApiError ? err.detail : "Failed to load follow-ups.");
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
      await veriherdApi.recovery.closeCase(c.id, { version: c.version });
      toast.success("Recovery case closed by veterinarian");
      await loadRecovery();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to close case.");
    }
  };

  const handleScheduleFollowup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCaseId || !dueAt) return;
    try {
      await veriherdApi.recovery.scheduleFollowup(selectedCaseId, {
        due_at: new Date(dueAt).toISOString(),
        notes: fuNotes.trim() || null,
      });
      toast.success("Follow-up scheduled");
      setFuNotes("");
      await loadFollowups(selectedCaseId);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to schedule follow-up.");
    }
  };

  const handleCompleteFollowup = async (f: FollowupResponse) => {
    try {
      await veriherdApi.recovery.completeFollowup(f.id, {
        version: f.version,
        completed_at: new Date().toISOString(),
      });
      toast.success("Follow-up completed");
      await loadFollowups(selectedCaseId);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to complete follow-up.");
    }
  };

  const handleVerifyFollowup = async (f: FollowupResponse) => {
    try {
      await veriherdApi.recovery.verifyFollowup(f.id, {
        version: f.version,
      });
      toast.success("Follow-up verified by veterinarian");
      await loadFollowups(selectedCaseId);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to verify follow-up.");
    }
  };

  const handleCancelFollowup = async (f: FollowupResponse) => {
    if (typeof window !== "undefined" && !window.confirm("Cancel this scheduled follow-up?")) {
      return;
    }
    try {
      await veriherdApi.recovery.cancelFollowup(f.id, {
        version: f.version,
        reason: "Cancelled by farm user",
      });
      toast.success("Follow-up cancelled");
      await loadFollowups(selectedCaseId);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to cancel follow-up.");
    }
  };

  const handleUpdateCase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editCase) return;
    try {
      await veriherdApi.recovery.updateCase(editCase.id, {
        version: editCase.version,
        due_date: editDueDate || null,
        status: editCaseStatus,
      });
      toast.success("Recovery case updated");
      setEditCase(null);
      await loadRecovery();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to update recovery case.");
    }
  };

  const handleLookupMedia = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lookupMediaId.trim()) return;
    try {
      const meta = await veriherdApi.media.getMetadata(lookupMediaId.trim());
      setUploadedMedia((prev) =>
        prev.some((m) => m.id === meta.id) ? prev : [meta, ...prev]
      );
      setLookupMediaId("");
      toast.success("Media metadata loaded");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Media not found or inaccessible.");
    }
  };

  const handleCreateDeclaration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId) return;
    try {
      await veriherdApi.interventions.createDrugDeclaration(selectedFarmId, {
        declaration_type: declType,
        drug_name: drugName.trim() || null,
        statement_text: statementText.trim() || null,
      });
      toast.success("Drug declaration recorded");
      setDrugName("");
      setStatementText("");
      await loadRecovery();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to create declaration.");
    }
  };

  const handleVerifyDeclaration = async (id: string, status: "verified" | "flagged") => {
    try {
      await veriherdApi.interventions.verifyDrugDeclaration(id, {
        verification_status: status,
      });
      toast.success(`Declaration marked ${status}`);
      await loadRecovery();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to verify declaration.");
    }
  };

  const handleMediaUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFarmId || !mediaFile) return;
    setUploadingMedia(true);
    try {
      const meta = await veriherdApi.media.registerMetadata(selectedFarmId, {
        purpose: mediaPurpose,
        original_filename: mediaFile.name,
        mime_type: mediaFile.type || "application/octet-stream",
        size_bytes: mediaFile.size,
      });
      const signed = await veriherdApi.media.createUploadUrl(meta.id);
      await veriherdApi.media.uploadBinaryToSignedUrl(
        signed.signed_url,
        signed.http_method,
        mediaFile
      );
      setUploadedMedia((prev) => [meta, ...prev]);
      setMediaFile(null);
      toast.success("Private media uploaded via signed URL");
    } catch (err) {
      toast.error(
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
          ? err.message
          : "Media upload failed."
      );
    } finally {
      setUploadingMedia(false);
    }
  };

  const handleDownloadMedia = async (mediaId: string) => {
    try {
      const signed = await veriherdApi.media.getDownloadUrl(mediaId, 300);
      window.open(signed.signed_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Unable to issue download URL.");
    }
  };

  const handleDeleteMedia = async (mediaId: string) => {
    try {
      await veriherdApi.media.delete(mediaId);
      setUploadedMedia((prev) => prev.filter((m) => m.id !== mediaId));
      toast.success("Private media deleted");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Unable to delete media.");
    }
  };

  if (!selectedFarmId) return <EmptyFarmState />;
  if (loading && cases.length === 0) return <LoadingState label="Loading recovery cases & follow-ups..." />;

  return (
    <div className="space-y-4">
      {error && <ErrorState message={error} onRetry={() => void loadRecovery()} />}

      <Tabs defaultValue={initialTab}>
        <TabsList className="flex-wrap h-auto">
          <TabsTrigger value="cases">Recovery Cases ({cases.length})</TabsTrigger>
          <TabsTrigger value="reminders">Reminders ({reminders.length})</TabsTrigger>
          <TabsTrigger value="drugs">Drug Declarations ({declarations.length})</TabsTrigger>
          <TabsTrigger value="media">Private Evidence Media</TabsTrigger>
        </TabsList>

        <TabsContent value="cases" className="pt-3 grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <Stethoscope className="h-4 w-4 text-forest" />
                Farm Recovery Cases
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {cases.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4">No recovery cases recorded.</p>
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
                      <span className="font-semibold">Case {c.id.slice(0, 8)}</span>
                      <Badge variant="outline" className="capitalize">{c.status}</Badge>
                    </div>
                    <p className="text-muted-foreground">
                      Animal: {c.animal_id.slice(0, 8)} · Opened: {new Date(c.opened_at).toLocaleDateString()}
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
                          Update Case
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
                          Close Case (Vet)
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
              <CardTitle className="text-sm">Follow-ups ({followups.length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {selectedCaseId && canWrite && (
                <form onSubmit={handleScheduleFollowup} className="space-y-2 border-b border-border pb-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <Input type="datetime-local" required value={dueAt} onChange={(e) => setDueAt(e.target.value)} className="text-xs" />
                    <Input value={fuNotes} onChange={(e) => setFuNotes(e.target.value)} placeholder="Follow-up notes..." className="text-xs" />
                  </div>
                  <Button type="submit" size="sm" className="bg-forest text-white h-7 text-xs">
                    Schedule Follow-up
                  </Button>
                </form>
              )}

              {followups.length === 0 ? (
                <p className="text-xs text-muted-foreground">Select a recovery case to view follow-ups.</p>
              ) : (
                followups.map((f) => (
                  <div key={f.id} className="rounded-md border border-border p-2.5 text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">Due: {new Date(f.due_at).toLocaleString()}</span>
                      <div className="flex gap-1">
                        <Badge variant="outline" className="text-[10px]">{f.status}</Badge>
                        <Badge variant="outline" className="text-[10px]">
                          {f.verified_at ? "vet_verified" : "unverified"}
                        </Badge>
                      </div>
                    </div>
                    {f.notes && <p className="text-muted-foreground">{f.notes}</p>}
                    <div className="flex gap-1.5">
                      {canWrite && f.status === "planned" && (
                        <>
                          <Button size="sm" variant="outline" className="h-6 text-[11px]" onClick={() => void handleCompleteFollowup(f)}>
                            Complete
                          </Button>
                          <Button size="sm" variant="outline" className="h-6 text-[11px] text-red-muted" onClick={() => void handleCancelFollowup(f)}>
                            Cancel
                          </Button>
                        </>
                      )}
                      {isVet && !f.verified_at && (
                        <Button size="sm" variant="outline" className="h-6 text-[11px]" onClick={() => void handleVerifyFollowup(f)}>
                          Verify (Vet)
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
                Farm Follow-up Reminders
              </CardTitle>
              {canWrite && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void veriherdApi.recovery.syncOverdueReminders(selectedFarmId).then(() => loadRecovery())}
                >
                  <RefreshCw className="h-3.5 w-3.5 mr-1.5" />
                  Sync Overdue
                </Button>
              )}
            </CardHeader>
            <CardContent className="space-y-2">
              {reminders.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4">No reminders recorded.</p>
              ) : (
                reminders.map((r) => (
                  <div key={r.id} className="flex items-center justify-between rounded-md border border-border p-3 text-xs">
                    <div>
                      <p className="font-medium capitalize">{r.reminder_type.replace(/_/g, " ")}</p>
                      <p className="text-muted-foreground">
                        Scheduled: {new Date(r.scheduled_for).toLocaleString()} · Status: {r.status}
                      </p>
                    </div>
                    {canAck && (r.status === "pending" || r.status === "dispatched") && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 text-xs"
                        onClick={() => void veriherdApi.recovery.acknowledgeReminder(r.id).then(() => loadRecovery())}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5 mr-1 text-forest" />
                        Acknowledge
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
              <CardTitle className="text-sm">Record Drug Declaration</CardTitle>
            </CardHeader>
            <CardContent>
              {!canWrite ? (
                <PermissionNotice requiredRole="owner, farmer, or veterinarian" currentRole={selectedFarmRole} />
              ) : (
                <form onSubmit={handleCreateDeclaration} className="space-y-2.5">
                  <Select value={declType} onValueChange={(v) => setDeclType(v as typeof declType)}>
                    <SelectTrigger className="text-xs"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="zero_oxytocin_pledge">Zero Oxytocin Pledge</SelectItem>
                      <SelectItem value="intervention_drug_record">Intervention Drug Record</SelectItem>
                      <SelectItem value="withdrawal_notice">Withdrawal Notice</SelectItem>
                      <SelectItem value="other">Other</SelectItem>
                    </SelectContent>
                  </Select>
                  <Input value={drugName} onChange={(e) => setDrugName(e.target.value)} placeholder="Drug name (optional)" className="text-xs" />
                  <Input value={statementText} onChange={(e) => setStatementText(e.target.value)} placeholder="Declaration statement..." className="text-xs" />
                  <Button type="submit" size="sm" className="w-full bg-forest text-white">Submit Declaration</Button>
                </form>
              )}
            </CardContent>
          </Card>

          <Card className="border-border bg-white lg:col-span-2">
            <CardHeader className="pb-2"><CardTitle className="text-sm">Farm Drug Declarations</CardTitle></CardHeader>
            <CardContent className="space-y-2">
              {declarations.length === 0 ? (
                <p className="text-xs text-muted-foreground">No declarations recorded.</p>
              ) : (
                declarations.map((d) => (
                  <div key={d.id} className="rounded-md border border-border p-3 text-xs flex justify-between items-center gap-2">
                    <div>
                      <p className="font-medium capitalize">{d.declaration_type.replace(/_/g, " ")}</p>
                      <p className="text-muted-foreground">{d.drug_name || d.statement_text || "Recorded"}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant="outline">{d.verification_status}</Badge>
                      {isVet && d.verification_status === "not_verified" && (
                        <Button size="sm" variant="outline" className="h-6 text-[11px]" onClick={() => void handleVerifyDeclaration(d.id, "verified")}>
                          Verify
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
                Private Evidence Media (Supabase Signed URLs)
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {!canWrite ? (
                <PermissionNotice requiredRole="owner, farmer, or veterinarian" currentRole={selectedFarmRole} />
              ) : (
                <form onSubmit={handleMediaUpload} className="grid grid-cols-1 sm:grid-cols-3 gap-2 items-end">
                  <div className="space-y-1">
                    <Label className="text-xs">Purpose</Label>
                    <Select value={mediaPurpose} onValueChange={(v) => setMediaPurpose(v as MediaPurpose)}>
                      <SelectTrigger className="text-xs"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="followup_evidence">Follow-up Evidence</SelectItem>
                        <SelectItem value="prescription">Prescription</SelectItem>
                        <SelectItem value="field_check_evidence">Field Check Evidence</SelectItem>
                        <SelectItem value="calf_handover_photo">Calf Handover Photo</SelectItem>
                        <SelectItem value="calf_survival_photo">Calf Survival Photo</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label className="text-xs">File (JPEG, PNG, WEBP, PDF ≤ 20 MiB)</Label>
                    <Input
                      type="file"
                      accept="image/jpeg,image/png,image/webp,application/pdf"
                      onChange={(e) => setMediaFile(e.target.files?.[0] ?? null)}
                      className="text-xs"
                    />
                  </div>
                  <Button type="submit" size="sm" className="bg-forest text-white" disabled={!mediaFile || uploadingMedia}>
                    {uploadingMedia ? "Uploading..." : "Upload Private Media"}
                  </Button>
                </form>
              )}

              <form onSubmit={handleLookupMedia} className="flex gap-2 pt-2 border-t border-border">
                <Input
                  value={lookupMediaId}
                  onChange={(e) => setLookupMediaId(e.target.value)}
                  placeholder="Lookup existing Media UUID..."
                  className="font-mono text-xs"
                />
                <Button type="submit" size="sm" variant="outline" className="text-xs shrink-0">
                  Lookup Media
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
                          <Download className="h-3.5 w-3.5 mr-1" /> Download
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
            <DialogTitle>Update Recovery Case</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleUpdateCase} className="space-y-3 text-xs">
            <div className="space-y-1">
              <Label>Due Date</Label>
              <Input type="date" value={editDueDate} onChange={(e) => setEditDueDate(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Status</Label>
              <Select value={editCaseStatus} onValueChange={(v) => setEditCaseStatus(v as typeof editCaseStatus)}>
                <SelectTrigger className="text-xs"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="planned">planned</SelectItem>
                  <SelectItem value="not_verified">not_verified</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setEditCase(null)}>Cancel</Button>
              <Button type="submit" className="bg-forest text-white">Save Changes</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default function RecoveryPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading recovery workspace..." />}>
      <RecoveryWorkspaceInner />
    </Suspense>
  );
}
