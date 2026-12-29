"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  Check,
  FileCheck2,
  Minus,
  Pencil,
  Plus,
  Send,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import {
  formatBreedLabel,
  formatDynamicStatusLabel,
  formatSexLabel,
  formatSpeciesLabel,
  useLanguage,
  useTranslations,
} from "@/i18n";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import { formatShortDate } from "@/lib/today-tasks";
import type {
  AiSummaryResponse,
  AnimalResponse,
  AnimalTransferResponse,
  InterventionResponse,
  ReproductiveEventResponse,
  TimelineEntry,
} from "@/types/api";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { AnimalIdBadge } from "@/components/shared/animal-id-badge";
import { EthicalNotice } from "@/components/shared/ethical-notice";
import { ErrorState, LoadingState } from "@/components/shared/state-views";

function VerificationPill({ status }: { status: string }) {
  const t = useTranslations();
  const label = formatDynamicStatusLabel(status, t);
  const norm = status.toLowerCase();
  if (norm === "verified" || norm === "accepted" || norm === "completed") {
    return (
      <Badge variant="success">
        <Check className="h-3 w-3" aria-hidden="true" />
        {label}
      </Badge>
    );
  }
  if (norm === "flagged" || norm === "rejected" || norm === "overdue") {
    return (
      <Badge variant="danger">
        <AlertCircle className="h-3 w-3" aria-hidden="true" />
        {label}
      </Badge>
    );
  }
  if (norm === "pending" || norm === "not_verified" || norm === "insufficient_evidence") {
    return (
      <Badge variant="warning">
        <AlertTriangle className="h-3 w-3" aria-hidden="true" />
        {label}
      </Badge>
    );
  }
  return (
    <Badge variant="neutral">
      <Minus className="h-3 w-3" aria-hidden="true" />
      {label}
    </Badge>
  );
}

export default function AnimalDetailPage() {
  const params = useParams<{ id: string }>();
  const animalId = params.id;
  const { selectedFarmId, selectedFarmRole } = useAuth();
  const t = useTranslations();
  const { locale } = useLanguage();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<
    { kind: "api"; detail: string } | { kind: "loadProfile" } | null
  >(null);
  const errorMessage =
    error === null
      ? null
      : error.kind === "api"
      ? error.detail
      : t.animalDetail.failedToLoadProfile;
  const [animal, setAnimal] = useState<AnimalResponse | null>(null);
  const [timeline, setTimeline] = useState<TimelineEntry[]>([]);
  const [events, setEvents] = useState<ReproductiveEventResponse[]>([]);
  const [interventions, setInterventions] = useState<InterventionResponse[]>([]);
  const [transfers, setTransfers] = useState<AnimalTransferResponse[]>([]);
  const [summaries, setSummaries] = useState<AiSummaryResponse[]>([]);

  const [editOpen, setEditOpen] = useState(false);
  const [editName, setEditName] = useState("");
  const [editBreed, setEditBreed] = useState("");

  const [itvOpen, setItvOpen] = useState(false);
  const [itvType, setItvType] = useState("");
  const [itvReason, setItvReason] = useState("");
  const [itvOutcome, setItvOutcome] = useState("");

  const [transferOpen, setTransferOpen] = useState(false);
  const [toFarmId, setToFarmId] = useState("");
  const [transferNotes, setTransferNotes] = useState("");

  const [deathOpen, setDeathOpen] = useState(false);
  const [deathDate, setDeathDate] = useState("");
  const [deathNote, setDeathNote] = useState("");

  const [aiQuestion, setAiQuestion] = useState("");
  const [aiBusy, setAiBusy] = useState(false);

  const loadProfile = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      try {
        const [a, tl, ev, itv, tr, ai] = await Promise.all([
          vatasaraApi.animals.get(animalId, signal),
          vatasaraApi.animals.timeline(animalId, { limit: 50, offset: 0 }, signal),
          vatasaraApi.reproduction.listEvents(animalId, { limit: 50, offset: 0 }, signal),
          vatasaraApi.interventions.listForAnimal(animalId, { limit: 50, offset: 0 }, signal),
          vatasaraApi.animals.listTransfers(animalId, { limit: 50, offset: 0 }, signal),
          vatasaraApi.ai.listSummaries(animalId, { limit: 20, offset: 0 }, signal),
        ]);
        if (signal?.aborted) return;
        setAnimal(a);
        setEditName(a.display_name ?? "");
        setEditBreed(a.breed ?? "");
        setTimeline(tl.entries);
        setEvents(ev.items);
        setInterventions(itv.items);
        setTransfers(tr.items);
        setSummaries(ai.items);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setAnimal(null);
        setError(
          err instanceof ApiError
            ? { kind: "api", detail: err.detail }
            : { kind: "loadProfile" }
        );
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [animalId]
  );

  useEffect(() => {
    const ac = new AbortController();
    void loadProfile(ac.signal);
    return () => ac.abort();
  }, [loadProfile]);

  const canWriteAnimal = selectedFarmRole === "owner" || selectedFarmRole === "farmer";
  const canWriteClinical =
    selectedFarmRole === "owner" ||
    selectedFarmRole === "farmer" ||
    selectedFarmRole === "veterinarian";
  const isOwner = selectedFarmRole === "owner";
  const isVet = selectedFarmRole === "veterinarian";

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!animal) return;
    try {
      await vatasaraApi.animals.update(animal.id, {
        version: animal.version,
        display_name: editName.trim() || null,
        breed: editBreed.trim() || null,
      });
      toast.success(t.animalDetail.profileUpdated);
      setEditOpen(false);
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.animalDetail.failedToUpdate);
    }
  };

  const handleCreateIntervention = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!animal) return;
    try {
      await vatasaraApi.interventions.create(animal.id, {
        intervention_type: itvType.trim(),
        clinical_reason: itvReason.trim(),
        outcome: itvOutcome.trim() || null,
        occurred_at: new Date().toISOString(),
      });
      toast.success(t.animalDetail.interventionRecorded);
      setItvOpen(false);
      setItvType("");
      setItvReason("");
      setItvOutcome("");
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.animalDetail.failedToRecordIntervention);
    }
  };

  const handleInitiateTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!animal) return;
    try {
      await vatasaraApi.animals.initiateTransfer(animal.id, {
        to_farm_id: toFarmId.trim(),
        notes: transferNotes.trim() || null,
      });
      toast.success(t.animalDetail.transferInitiated);
      setTransferOpen(false);
      setToFarmId("");
      setTransferNotes("");
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.animalDetail.failedToInitiateTransfer);
    }
  };

  const handleReportDeath = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!animal) return;
    try {
      await vatasaraApi.animals.reportDeath(animal.id, {
        version: animal.version,
        deceased_at: new Date(deathDate).toISOString(),
        note: deathNote.trim() || null,
      });
      toast.success(t.animalDetail.deathReported);
      setDeathOpen(false);
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.animalDetail.failedToReportDeath);
    }
  };

  const handleVerifyDeath = async (status: "verified" | "flagged") => {
    if (!animal) return;
    try {
      await vatasaraApi.animals.verifyDeath(animal.id, {
        version: animal.version,
        death_verification_status: status,
      });
      toast.success(`${t.animalDetail.deathMarked} ${status}`);
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.animalDetail.failedToVerifyDeath);
    }
  };

  const handleGeneratePassport = async () => {
    if (!animal) return;
    try {
      const p = await vatasaraApi.passports.generatePassport(animal.id, {});
      toast.success(`${t.animalDetail.passportGenerated} (${p.id.slice(0, 8)})`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.animalDetail.unableToGeneratePassport);
    }
  };

  const handleGenerateAi = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!animal || !aiQuestion.trim()) return;
    setAiBusy(true);
    try {
      await vatasaraApi.ai.generateSummary(animal.id, {
        question_text: aiQuestion.trim(),
      });
      toast.success(t.animalDetail.summaryGenerated);
      setAiQuestion("");
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.animalDetail.failedToGenerateSummary);
    } finally {
      setAiBusy(false);
    }
  };

  const handleVerifyIntervention = async (
    itv: InterventionResponse,
    status: "verified" | "flagged"
  ) => {
    try {
      await vatasaraApi.interventions.verify(itv.id, {
        version: itv.version,
        vet_verification_status: status,
      });
      toast.success(`${t.animalDetail.interventionMarked} ${status}`);
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : t.animalDetail.failedToVerifyIntervention);
    }
  };

  const handleTransferAction = async (
    transferId: string,
    action: "accept" | "reject" | "cancel"
  ) => {
    const label =
      action === "accept"
        ? t.animalDetail.acceptTransferConfirm
        : action === "reject"
        ? t.animalDetail.rejectTransferConfirm
        : t.animalDetail.cancelTransferConfirm;
    if (typeof window !== "undefined" && !window.confirm(label)) return;
    try {
      if (action === "accept") {
        await vatasaraApi.animals.acceptTransfer(transferId, {});
        toast.success(t.animalDetail.transferAccepted);
      } else if (action === "reject") {
        await vatasaraApi.animals.rejectTransfer(transferId, {});
        toast.success(t.animalDetail.transferRejected);
      } else {
        await vatasaraApi.animals.cancelTransfer(transferId, {});
        toast.success(t.animalDetail.transferCancelled);
      }
      await loadProfile();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : 
          action === "accept" ? t.animalDetail.failedToAcceptTransfer :
          action === "reject" ? t.animalDetail.failedToRejectTransfer :
          t.animalDetail.failedToCancelTransfer
      );
    }
  };

  if (loading) {
    return <LoadingState label={t.animalDetail.loadingProfile} />;
  }

  if (error || !animal) {
    return (
      <div className="space-y-4">
        <Button asChild variant="outline" size="sm">
          <Link href="/animals">
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            {t.animalDetail.backToHerd}
          </Link>
        </Button>
        <ErrorState
          title={t.animalDetail.unableToOpenProfile}
          message={errorMessage || t.animalDetail.animalNotFound}
          onRetry={() => void loadProfile()}
        />
      </div>
    );
  }

  const displayName =
    animal.display_name?.trim() ||
    animal.pashu_aadhaar_tag ||
    animal.id.slice(0, 8);
  const badgeTone =
    animal.death_verification_status === "pending_vet_verification"
      ? "urgent"
      : animal.status === "active"
      ? "gold"
      : "neutral";

  return (
    <div className="space-y-5">
      {/* Back link + Prominent Animal Identity Header */}
      <div className="space-y-4 border-b-2 border-ink pb-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button asChild variant="outline" size="sm">
            <Link href="/animals">
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              {t.animalDetail.allAnimals}
            </Link>
          </Button>
          <span className="font-mono text-[11px] text-muted-foreground">
            {t.animalDetail.idLabel} {animal.id.slice(0, 8)} · v{animal.version}
          </span>
        </div>

        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex items-start gap-3.5 min-w-0">
            <AnimalIdBadge
              code={animal.pashu_aadhaar_tag ?? animal.id}
              fullTag={animal.pashu_aadhaar_tag ?? animal.id}
              size="lg"
              tone={badgeTone}
            />
            <div className="min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="font-display text-[28px] sm:text-[34px] font-extrabold leading-none tracking-tight text-ink truncate">
                  {displayName}
                </h1>
                <Badge
                  variant={
                    animal.status === "active"
                      ? "success"
                      : animal.status === "deceased"
                      ? "danger"
                      : "neutral"
                  }
                  className="capitalize"
                >
                  {animal.status === "active" ? (
                    <Check className="h-3 w-3" aria-hidden="true" />
                  ) : animal.status === "deceased" ? (
                    <AlertCircle className="h-3 w-3" aria-hidden="true" />
                  ) : (
                    <Minus className="h-3 w-3" aria-hidden="true" />
                  )}
                  {formatDynamicStatusLabel(animal.status, t)}
                </Badge>
              </div>
              <p className="text-xs sm:text-sm text-muted-foreground">
                <strong className="text-ink">{formatSpeciesLabel(animal.species, t)}</strong> ·{" "}
                {animal.breed ? formatBreedLabel(animal.breed, t) : t.animalDetail.breedNotRecorded} · {formatSexLabel(animal.sex, t)} · {t.animalDetail.tag}{" "}
                <span className="font-mono text-ink">
                  {animal.pashu_aadhaar_tag || t.animalDetail.notRecorded}
                </span>
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0 no-print">
            {canWriteAnimal && (
              <Button size="sm" variant="outline" onClick={() => setEditOpen(true)}>
                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                {t.animalDetail.editProfile}
              </Button>
            )}
            {(isOwner || isVet) && (
              <Button
                size="sm"
                variant="outline"
                onClick={() => void handleGeneratePassport()}
              >
                <FileCheck2 className="h-3.5 w-3.5" aria-hidden="true" />
                {t.animalDetail.issuePassport}
              </Button>
            )}
            {isOwner && animal.status === "active" && (
              <Button size="sm" variant="outline" onClick={() => setTransferOpen(true)}>
                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                {t.animalDetail.transfer}
              </Button>
            )}
            {canWriteClinical && animal.status !== "deceased" && (
              <Button
                size="sm"
                variant="destructive"
                onClick={() => setDeathOpen(true)}
              >
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                {t.animalDetail.reportDeath}
              </Button>
            )}
          </div>
        </div>
      </div>

      {/* Real backend identity facts strip (zero fabricated metrics) */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <Card className="bg-surface">
          <CardContent className="p-3.5">
            <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
              {t.animalDetail.pashuAadhaarTag}
            </p>
            <p className="mt-1 font-mono text-sm font-bold text-ink truncate">
              {animal.pashu_aadhaar_tag || t.animalDetail.notRecorded}
            </p>
          </CardContent>
        </Card>
        <Card className="bg-surface">
          <CardContent className="p-3.5">
            <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
              {t.animalDetail.dateOfBirth}
            </p>
            <p className="mt-1 font-display text-lg font-bold text-ink tabular-nums">
              {animal.dob ? formatShortDate(animal.dob, locale) : t.animalDetail.notRecorded}
              {animal.dob && animal.dob_is_estimated ? (
                <span className="ml-1 font-sans text-[11px] font-medium text-muted-foreground">
                  ({t.animals.estimated})
                </span>
              ) : null}
            </p>
          </CardContent>
        </Card>
        <Card className="bg-surface">
          <CardContent className="p-3.5">
            <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
              {t.animalDetail.reproductiveEvents}
            </p>
            <p className="mt-1 font-display text-lg font-bold text-ink tabular-nums">
              {events.length}
            </p>
          </CardContent>
        </Card>
        <Card className="bg-surface">
          <CardContent className="p-3.5">
            <p className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
              {t.animalDetail.interventionsLogged}
            </p>
            <p className="mt-1 font-display text-lg font-bold text-ink tabular-nums">
              {interventions.length}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Death verification banner */}
      {animal.death_verification_status === "pending_vet_verification" && (
        <Alert variant="urgent" title={t.animalDetail.deathReportAwaiting}>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1">
            <p className="text-xs text-[#6D1E14]">
              {t.animalDetail.reportedDate}:{" "}
              {animal.deceased_at ? formatShortDate(animal.deceased_at) : t.animalDetail.recorded}.{" "}
              {isVet
                ? t.animalDetail.reviewVerifyPrompt
                : t.animalDetail.vetMustVerify}
            </p>
            {isVet && (
              <div className="flex gap-2 shrink-0">
                <Button
                  size="sm"
                  variant="forest"
                  onClick={() => void handleVerifyDeath("verified")}
                >
                  {t.animalDetail.verifyDeath}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void handleVerifyDeath("flagged")}
                >
                  {t.animalDetail.flag}
                </Button>
              </div>
            )}
          </div>
        </Alert>
      )}

      {/* Tabbed history */}
      <Tabs defaultValue="timeline">
        <TabsList className="flex-wrap h-auto">
          <TabsTrigger value="timeline">{t.animalDetail.timeline} ({timeline.length})</TabsTrigger>
          <TabsTrigger value="reproduction">{t.animalDetail.reproductive} ({events.length})</TabsTrigger>
          <TabsTrigger value="interventions">{t.animalDetail.interventions} ({interventions.length})</TabsTrigger>
          <TabsTrigger value="transfers">{t.animalDetail.transfers} ({transfers.length})</TabsTrigger>
          <TabsTrigger value="ai">{t.animalDetail.aiSummaries} ({summaries.length})</TabsTrigger>
        </TabsList>

        <TabsContent value="timeline">
          <Card emphasis="strong" className="bg-surface">
            <CardContent className="p-4 sm:p-5">
              {timeline.length === 0 ? (
                <p className="text-xs sm:text-sm text-muted-foreground py-4">
                  {t.animalDetail.noEventsRecorded}
                </p>
              ) : (
                <ul className="space-y-3">
                  {timeline.map((item) => (
                    <li
                      key={`${item.entry_type}-${item.entry_id}`}
                      className="border-l-4 border-header bg-canvas px-3.5 py-2.5 rounded-r-sm"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-display text-[15px] font-bold text-ink capitalize">
                            {item.entry_type.replace(/_/g, " ")}
                          </span>
                          {item.status && <VerificationPill status={item.status} />}
                        </div>
                        <span className="text-[11px] font-semibold text-muted-foreground tabular-nums">
                          {new Date(item.occurred_at).toLocaleString()}
                        </span>
                      </div>
                      {item.summary && (
                        <p className="text-xs text-muted-foreground mt-1 leading-relaxed">
                          {item.summary}
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="reproduction">
          <Card emphasis="strong" className="bg-surface">
            <CardHeader className="pb-3 border-b border-rule flex flex-row items-center justify-between gap-2">
              <CardTitle>{t.animalDetail.reproductiveHistory}</CardTitle>
              <Button asChild size="sm" variant="outline">
                <Link href="/reproductive-care">{t.animalDetail.openBreeding}</Link>
              </Button>
            </CardHeader>
            <CardContent className="p-0">
              {events.length === 0 ? (
                <p className="text-xs sm:text-sm text-muted-foreground p-5">
                  {t.animalDetail.noReproductiveEvents}
                </p>
              ) : (
                <ul className="divide-y divide-rule">
                  {events.map((ev) => (
                    <li
                      key={ev.id}
                      className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                    >
                      <div className="space-y-0.5 min-w-0">
                        <p className="font-display text-base font-bold text-ink capitalize">
                          {formatDynamicStatusLabel(ev.event_type, t)}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {ev.notes || t.animalDetail.notRecorded}
                        </p>
                      </div>
                      <div className="flex sm:flex-col items-center sm:items-end gap-2 shrink-0">
                        <VerificationPill status={ev.vet_verification_status} />
                        <span className="text-[11px] font-semibold text-muted-foreground tabular-nums">
                          {formatShortDate(ev.occurred_at)}
                        </span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="interventions">
          <Card emphasis="strong" className="bg-surface">
            <CardHeader className="pb-3 border-b border-rule flex flex-row items-center justify-between gap-2">
              <CardTitle>{t.animalDetail.clinicalInterventions}</CardTitle>
              {canWriteClinical && (
                <Button size="sm" onClick={() => setItvOpen(true)}>
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  {t.animalDetail.recordIntervention}
                </Button>
              )}
            </CardHeader>
            <CardContent className="p-0">
              {interventions.length === 0 ? (
                <p className="text-xs sm:text-sm text-muted-foreground p-5">
                  {t.animalDetail.noInterventionsLogged}
                </p>
              ) : (
                <ul className="divide-y divide-rule">
                  {interventions.map((itv) => (
                    <li
                      key={itv.id}
                      className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                    >
                      <div className="space-y-0.5 min-w-0">
                        <p className="font-display text-base font-bold text-ink">
                          {itv.intervention_type}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          <strong className="text-ink">{t.animalDetail.clinicalReason}:</strong> {itv.clinical_reason}
                        </p>
                        {itv.outcome && (
                          <p className="text-xs text-muted-foreground">
                            <strong className="text-ink">{t.animalDetail.outcome}:</strong> {itv.outcome}
                          </p>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-2 shrink-0">
                        <VerificationPill status={itv.vet_verification_status} />
                        {isVet && itv.vet_verification_status === "not_verified" && (
                          <>
                            <Button
                              size="sm"
                              variant="forest"
                              onClick={() => void handleVerifyIntervention(itv, "verified")}
                            >
                              {t.animalDetail.verifyIntervention}
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => void handleVerifyIntervention(itv, "flagged")}
                            >
                              {t.animalDetail.flag}
                            </Button>
                          </>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="transfers">
          <Card emphasis="strong" className="bg-surface">
            <CardHeader className="pb-3 border-b border-rule">
              <CardTitle>{t.animalDetail.transfers}</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              {transfers.length === 0 ? (
                <p className="text-xs sm:text-sm text-muted-foreground p-5">
                  {t.animalDetail.noTransferHistory}
                </p>
              ) : (
                <ul className="divide-y divide-rule">
                  {transfers.map((tr) => (
                    <li
                      key={tr.id}
                      className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                    >
                      <div className="space-y-0.5 min-w-0">
                        <p className="font-mono text-xs font-bold text-ink">
                          {tr.from_farm_id.slice(0, 8)} → {tr.to_farm_id.slice(0, 8)}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {tr.notes || t.animalDetail.notRecorded}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2 shrink-0">
                        <VerificationPill status={tr.status} />
                        {tr.status === "pending" && isOwner && selectedFarmId === tr.to_farm_id && (
                          <>
                            <Button
                              size="sm"
                              variant="forest"
                              onClick={() => void handleTransferAction(tr.id, "accept")}
                            >
                              {t.animalDetail.acceptTransfer}
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => void handleTransferAction(tr.id, "reject")}
                            >
                              {t.animalDetail.rejectTransfer}
                            </Button>
                          </>
                        )}
                        {tr.status === "pending" && isOwner && selectedFarmId === tr.from_farm_id && (
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={() => void handleTransferAction(tr.id, "cancel")}
                          >
                            {t.animalDetail.cancel}
                          </Button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="ai" className="space-y-4">
          <EthicalNotice tone="sage" title={t.animalDetail.aiNoticeTitle}>
            {t.animalDetail.aiNoticeDescription}
          </EthicalNotice>

          <Card emphasis="strong" className="bg-surface">
            <CardHeader className="pb-3 border-b border-rule">
              <CardTitle className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-header" aria-hidden="true" />
                {t.animalDetail.askQuestion}
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 sm:p-5 space-y-4">
              <form onSubmit={handleGenerateAi} className="flex flex-col sm:flex-row gap-2.5">
                <Input
                  value={aiQuestion}
                  onChange={(e) => setAiQuestion(e.target.value)}
                  placeholder={t.animalDetail.questionPrompt}
                  aria-label={t.animalDetail.aiAriaLabel}
                />
                <Button type="submit" disabled={aiBusy} className="shrink-0">
                  {aiBusy ? t.animalDetail.generatingSummary : t.animalDetail.generateSummary}
                </Button>
              </form>

              {summaries.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  {t.animalDetail.noAiSummaries}
                </p>
              ) : (
                <ul className="space-y-3">
                  {summaries.map((s) => (
                    <li
                      key={s.id}
                      className="rounded-sm border border-rule-strong bg-canvas p-4 space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-display text-[15px] font-bold text-ink">
                          {s.question_text}
                        </span>
                        <VerificationPill status={s.status} />
                      </div>
                      <p className="whitespace-pre-wrap text-xs sm:text-sm text-ink leading-relaxed">
                        {s.summary_text}
                      </p>
                      <p className="text-[11px] font-medium text-muted-foreground">
                        {s.disclaimer_label}
                      </p>
                      {s.source_event_ids.length > 0 && (
                        <p className="text-[11px] font-mono text-muted-foreground break-all">
                          {t.animalDetail.citedRecordIds}: {s.source_event_ids.join(", ")}
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      {/* Dialogs */}
      <Dialog open={editOpen} onOpenChange={setEditOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.animalDetail.editAnimalProfile}</DialogTitle>
            <DialogDescription>
              {t.animalDetail.editAnimalDescription}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleUpdate} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="edit-animal-name">{t.animalDetail.animalName}</Label>
              <Input
                id="edit-animal-name"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="edit-animal-breed">{t.animalDetail.breed}</Label>
              <Input
                id="edit-animal-breed"
                value={editBreed}
                onChange={(e) => setEditBreed(e.target.value)}
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setEditOpen(false)}>
                {t.animalDetail.cancel}
              </Button>
              <Button type="submit">{t.animalDetail.saveChanges}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={itvOpen} onOpenChange={setItvOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.animalDetail.recordIntervention}</DialogTitle>
            <DialogDescription>
              {t.animalDetail.logInterventionDescription}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreateIntervention} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="itv-type">{t.animalDetail.interventionType} *</Label>
              <Input
                id="itv-type"
                required
                value={itvType}
                onChange={(e) => setItvType(e.target.value)}
                placeholder={t.animalDetail.interventionTypePlaceholder}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="itv-reason">{t.animalDetail.clinicalReason} *</Label>
              <Textarea
                id="itv-reason"
                required
                value={itvReason}
                onChange={(e) => setItvReason(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="itv-outcome">{t.animalDetail.outcome}</Label>
              <Input
                id="itv-outcome"
                value={itvOutcome}
                onChange={(e) => setItvOutcome(e.target.value)}
                placeholder={t.animalDetail.optional}
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setItvOpen(false)}>
                {t.animalDetail.cancel}
              </Button>
              <Button type="submit">{t.animalDetail.recordIntervention}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={transferOpen} onOpenChange={setTransferOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.animalDetail.initiateTransfer}</DialogTitle>
            <DialogDescription>
              {t.animalDetail.initiateTransferDescription}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleInitiateTransfer} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="transfer-farm-id">{t.animalDetail.destinationFarmUuid} *</Label>
              <Input
                id="transfer-farm-id"
                required
                value={toFarmId}
                onChange={(e) => setToFarmId(e.target.value)}
                placeholder="UUID"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="transfer-notes">{t.animalDetail.notes}</Label>
              <Textarea
                id="transfer-notes"
                value={transferNotes}
                onChange={(e) => setTransferNotes(e.target.value)}
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setTransferOpen(false)}
              >
                {t.animalDetail.cancel}
              </Button>
              <Button type="submit">{t.animalDetail.initiateTransfer}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={deathOpen} onOpenChange={setDeathOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.animalDetail.reportAnimalDeath}</DialogTitle>
            <DialogDescription>
              {t.animalDetail.reportDeathDescription}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleReportDeath} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="death-date">{t.animalDetail.dateAndTime} *</Label>
              <Input
                id="death-date"
                type="datetime-local"
                required
                value={deathDate}
                onChange={(e) => setDeathDate(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="death-note">{t.animalDetail.notes}</Label>
              <Textarea
                id="death-note"
                value={deathNote}
                onChange={(e) => setDeathNote(e.target.value)}
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDeathOpen(false)}>
                {t.animalDetail.cancel}
              </Button>
              <Button type="submit" variant="destructive">
                {t.animalDetail.reportDeath}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
