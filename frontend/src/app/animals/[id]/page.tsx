"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, FileCheck2, Sparkles, Plus, Send, AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { veriherdApi } from "@/services/veriherd-api";
import type {
  AiSummaryResponse,
  AnimalResponse,
  AnimalTransferResponse,
  InterventionResponse,
  ReproductiveEventResponse,
  TimelineEntry,
} from "@/types/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ErrorState, LoadingState } from "@/components/shared/state-views";

export default function AnimalDetailPage() {
  const params = useParams<{ id: string }>();
  const animalId = params.id;
  const { selectedFarmId, selectedFarmRole } = useAuth();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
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

  const loadProfile = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const [a, tl, ev, itv, tr, ai] = await Promise.all([
        veriherdApi.animals.get(animalId, signal),
        veriherdApi.animals.timeline(animalId, { limit: 50, offset: 0 }, signal),
        veriherdApi.reproduction.listEvents(animalId, { limit: 50, offset: 0 }, signal),
        veriherdApi.interventions.listForAnimal(animalId, { limit: 50, offset: 0 }, signal),
        veriherdApi.animals.listTransfers(animalId, { limit: 50, offset: 0 }, signal),
        veriherdApi.ai.listSummaries(animalId, { limit: 20, offset: 0 }, signal),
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
      setError(err instanceof ApiError ? err.detail : "Failed to load animal profile.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [animalId]);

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
      await veriherdApi.animals.update(animal.id, {
        version: animal.version,
        display_name: editName.trim() || null,
        breed: editBreed.trim() || null,
      });
      toast.success("Animal profile updated");
      setEditOpen(false);
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to update animal.");
    }
  };

  const handleCreateIntervention = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!animal) return;
    try {
      await veriherdApi.interventions.create(animal.id, {
        intervention_type: itvType.trim(),
        clinical_reason: itvReason.trim(),
        outcome: itvOutcome.trim() || null,
        occurred_at: new Date().toISOString(),
      });
      toast.success("Intervention recorded");
      setItvOpen(false);
      setItvType("");
      setItvReason("");
      setItvOutcome("");
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to record intervention.");
    }
  };

  const handleInitiateTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!animal) return;
    try {
      await veriherdApi.animals.initiateTransfer(animal.id, {
        to_farm_id: toFarmId.trim(),
        notes: transferNotes.trim() || null,
      });
      toast.success("Transfer initiated");
      setTransferOpen(false);
      setToFarmId("");
      setTransferNotes("");
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to initiate transfer.");
    }
  };

  const handleReportDeath = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!animal) return;
    try {
      await veriherdApi.animals.reportDeath(animal.id, {
        version: animal.version,
        deceased_at: new Date(deathDate).toISOString(),
        note: deathNote.trim() || null,
      });
      toast.success("Death reported (pending vet verification)");
      setDeathOpen(false);
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to report death.");
    }
  };

  const handleVerifyDeath = async (status: "verified" | "flagged") => {
    if (!animal) return;
    try {
      await veriherdApi.animals.verifyDeath(animal.id, {
        version: animal.version,
        death_verification_status: status,
      });
      toast.success(`Death record marked ${status}`);
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to verify death.");
    }
  };

  const handleGeneratePassport = async () => {
    if (!animal) return;
    try {
      const p = await veriherdApi.passports.generatePassport(animal.id, {});
      toast.success(`Digital Welfare Passport generated (${p.id.slice(0, 8)})`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Unable to generate passport.");
    }
  };

  const handleGenerateAi = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!animal || !aiQuestion.trim()) return;
    setAiBusy(true);
    try {
      await veriherdApi.ai.generateSummary(animal.id, {
        question_text: aiQuestion.trim(),
      });
      toast.success("Grounded summary generated from DB records");
      setAiQuestion("");
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to generate summary.");
    } finally {
      setAiBusy(false);
    }
  };

  const handleVerifyIntervention = async (
    itv: InterventionResponse,
    status: "verified" | "flagged"
  ) => {
    try {
      await veriherdApi.interventions.verify(itv.id, {
        version: itv.version,
        vet_verification_status: status,
      });
      toast.success(`Intervention marked ${status}`);
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to verify intervention.");
    }
  };

  const handleTransferAction = async (
    transferId: string,
    action: "accept" | "reject" | "cancel"
  ) => {
    const label =
      action === "accept"
        ? "Accept this incoming animal transfer?"
        : action === "reject"
        ? "Reject this incoming animal transfer?"
        : "Cancel this outgoing animal transfer?";
    if (typeof window !== "undefined" && !window.confirm(label)) return;
    try {
      if (action === "accept") {
        await veriherdApi.animals.acceptTransfer(transferId, {});
        toast.success("Animal transfer accepted");
      } else if (action === "reject") {
        await veriherdApi.animals.rejectTransfer(transferId, {});
        toast.success("Animal transfer rejected");
      } else {
        await veriherdApi.animals.cancelTransfer(transferId, {});
        toast.success("Animal transfer cancelled");
      }
      await loadProfile();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : `Failed to ${action} transfer.`);
    }
  };

  if (loading) return <LoadingState label="Loading animal profile and clinical history..." />;
  if (error || !animal) return <ErrorState message={error || "Animal not found."} onRetry={() => void loadProfile()} />;

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Button asChild variant="outline" size="sm">
            <Link href="/animals">
              <ArrowLeft className="h-3.5 w-3.5 mr-1" />
              Herd
            </Link>
          </Button>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base font-semibold text-charcoal">
                {animal.display_name || animal.pashu_aadhaar_tag || animal.id.slice(0, 8)}
              </h2>
              <Badge variant="outline" className="capitalize text-[11px]">
                {animal.status}
              </Badge>
            </div>
            <p className="text-xs text-muted-foreground capitalize">
              {animal.species} · {animal.breed || "Breed not recorded"} · {animal.sex} · Tag:{" "}
              {animal.pashu_aadhaar_tag || "Not Recorded"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          {canWriteAnimal && (
            <Button size="sm" variant="outline" onClick={() => setEditOpen(true)}>
              Edit Profile
            </Button>
          )}
          {(isOwner || isVet) && (
            <Button size="sm" variant="outline" onClick={() => void handleGeneratePassport()}>
              <FileCheck2 className="h-3.5 w-3.5 mr-1.5" />
              Issue Passport
            </Button>
          )}
          {isOwner && animal.status === "active" && (
            <Button size="sm" variant="outline" onClick={() => setTransferOpen(true)}>
              <Send className="h-3.5 w-3.5 mr-1.5" />
              Transfer
            </Button>
          )}
          {canWriteClinical && animal.status !== "deceased" && (
            <Button
              size="sm"
              variant="outline"
              className="text-red-muted border-red-muted/30"
              onClick={() => setDeathOpen(true)}
            >
              <AlertTriangle className="h-3.5 w-3.5 mr-1.5" />
              Report Death
            </Button>
          )}
        </div>
      </div>

      {animal.death_verification_status === "pending_vet_verification" && isVet && (
        <Card className="border-mustard bg-mustard-soft/60">
          <CardContent className="p-3 flex items-center justify-between gap-3 text-xs">
            <span>
              Death reported ({animal.deceased_at || "date recorded"}). Veterinarian verification required.
            </span>
            <div className="flex gap-2">
              <Button size="sm" className="bg-forest text-white h-7 text-xs" onClick={() => void handleVerifyDeath("verified")}>
                Verify Death
              </Button>
              <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => void handleVerifyDeath("flagged")}>
                Flag
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      <Tabs defaultValue="timeline">
        <TabsList className="flex-wrap h-auto">
          <TabsTrigger value="timeline">Timeline ({timeline.length})</TabsTrigger>
          <TabsTrigger value="reproduction">Reproductive ({events.length})</TabsTrigger>
          <TabsTrigger value="interventions">Interventions ({interventions.length})</TabsTrigger>
          <TabsTrigger value="transfers">Transfers ({transfers.length})</TabsTrigger>
          <TabsTrigger value="ai">AI Summaries ({summaries.length})</TabsTrigger>
        </TabsList>

        <TabsContent value="timeline" className="pt-3">
          <Card className="border-border bg-white">
            <CardContent className="p-4 space-y-2.5">
              {timeline.length === 0 ? (
                <p className="text-xs text-muted-foreground">No clinical or lifecycle events recorded yet.</p>
              ) : (
                timeline.map((item) => (
                  <div key={`${item.entry_type}-${item.entry_id}`} className="border-l-2 border-forest pl-3 py-1">
                    <div className="flex items-center gap-2 text-xs font-medium text-charcoal">
                      <span className="capitalize">{item.entry_type.replace(/_/g, " ")}</span>
                      {item.status && (
                        <Badge variant="outline" className="text-[10px]">{item.status}</Badge>
                      )}
                      <span className="text-[11px] text-muted-foreground ml-auto">
                        {new Date(item.occurred_at).toLocaleString()}
                      </span>
                    </div>
                    {item.summary && (
                      <p className="text-xs text-muted-foreground mt-0.5">{item.summary}</p>
                    )}
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="reproduction" className="pt-3">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2 flex flex-row items-center justify-between">
              <CardTitle className="text-sm">Reproductive History</CardTitle>
              <Button asChild size="sm" variant="outline" className="h-7 text-xs">
                <Link href="/reproductive-care">Manage in Breeding</Link>
              </Button>
            </CardHeader>
            <CardContent className="space-y-2">
              {events.length === 0 ? (
                <p className="text-xs text-muted-foreground">No reproductive events recorded.</p>
              ) : (
                events.map((ev) => (
                  <div key={ev.id} className="rounded-md border border-border p-3 text-xs flex justify-between gap-2">
                    <div>
                      <p className="font-medium capitalize">{ev.event_type.replace(/_/g, " ")}</p>
                      <p className="text-muted-foreground">{ev.notes || "No notes"}</p>
                    </div>
                    <div className="text-right">
                      <Badge variant="outline" className="text-[10px]">
                        {ev.vet_verification_status}
                      </Badge>
                      <p className="text-[11px] text-muted-foreground mt-1">
                        {new Date(ev.occurred_at).toLocaleDateString()}
                      </p>
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="interventions" className="pt-3">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2 flex flex-row items-center justify-between">
              <CardTitle className="text-sm">Interventions</CardTitle>
              {canWriteClinical && (
                <Button size="sm" className="bg-forest text-white h-7 text-xs" onClick={() => setItvOpen(true)}>
                  <Plus className="h-3.5 w-3.5 mr-1" />
                  Record Intervention
                </Button>
              )}
            </CardHeader>
            <CardContent className="space-y-2">
              {interventions.length === 0 ? (
                <p className="text-xs text-muted-foreground">No interventions recorded.</p>
              ) : (
                interventions.map((itv) => (
                  <div key={itv.id} className="rounded-md border border-border p-3 text-xs flex flex-wrap justify-between items-center gap-2">
                    <div>
                      <p className="font-medium">{itv.intervention_type}</p>
                      <p className="text-muted-foreground">Reason: {itv.clinical_reason}</p>
                      {itv.outcome && <p className="text-muted-foreground">Outcome: {itv.outcome}</p>}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Badge variant="outline" className="text-[10px] h-fit">
                        {itv.vet_verification_status}
                      </Badge>
                      {isVet && itv.vet_verification_status === "not_verified" && (
                        <>
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-6 text-[11px]"
                            onClick={() => void handleVerifyIntervention(itv, "verified")}
                          >
                            Verify
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-6 text-[11px]"
                            onClick={() => void handleVerifyIntervention(itv, "flagged")}
                          >
                            Flag
                          </Button>
                        </>
                      )}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="transfers" className="pt-3">
          <Card className="border-border bg-white">
            <CardContent className="p-4 space-y-2">
              {transfers.length === 0 ? (
                <p className="text-xs text-muted-foreground">No farm transfers recorded.</p>
              ) : (
                transfers.map((tr) => (
                  <div key={tr.id} className="rounded-md border border-border p-3 text-xs flex flex-wrap justify-between items-center gap-2">
                    <div>
                      <p className="font-mono text-[11px]">
                        {tr.from_farm_id.slice(0, 8)} → {tr.to_farm_id.slice(0, 8)}
                      </p>
                      <p className="text-muted-foreground">{tr.notes || "No notes"}</p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Badge variant="outline" className="capitalize">{tr.status}</Badge>
                      {tr.status === "pending" && isOwner && selectedFarmId === tr.to_farm_id && (
                        <>
                          <Button
                            size="sm"
                            className="h-6 text-[11px] bg-forest text-white"
                            onClick={() => void handleTransferAction(tr.id, "accept")}
                          >
                            Accept
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-6 text-[11px]"
                            onClick={() => void handleTransferAction(tr.id, "reject")}
                          >
                            Reject
                          </Button>
                        </>
                      )}
                      {tr.status === "pending" && isOwner && selectedFarmId === tr.from_farm_id && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-6 text-[11px] text-red-muted"
                          onClick={() => void handleTransferAction(tr.id, "cancel")}
                        >
                          Cancel
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="ai" className="pt-3 space-y-3">
          <Card className="border-border bg-white">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-1.5">
                <Sparkles className="h-4 w-4 text-forest" />
                Grounded Database Summary (Non-Diagnostic)
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <form onSubmit={handleGenerateAi} className="flex gap-2">
                <Input
                  value={aiQuestion}
                  onChange={(e) => setAiQuestion(e.target.value)}
                  placeholder="Ask about recorded reproductive, recovery, or intervention history..."
                  className="text-xs"
                />
                <Button type="submit" size="sm" className="bg-forest text-white" disabled={aiBusy}>
                  {aiBusy ? "Generating..." : "Generate"}
                </Button>
              </form>
              <p className="text-[11px] text-muted-foreground">
                Summaries are deterministic syntheses citing database record UUIDs only — never veterinary diagnoses.
              </p>
              {summaries.map((s) => (
                <div key={s.id} className="rounded-md border border-border bg-warm/50 p-3 text-xs space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-charcoal">{s.question_text}</span>
                    <Badge variant="outline" className="text-[10px]">{s.status}</Badge>
                  </div>
                  <p className="whitespace-pre-wrap text-charcoal/90">{s.summary_text}</p>
                  {s.source_event_ids.length > 0 && (
                    <p className="text-[10px] font-mono text-muted-foreground">
                      Citations: {s.source_event_ids.join(", ")}
                    </p>
                  )}
                </div>
              ))}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      {/* Dialogs */}
      <Dialog open={editOpen} onOpenChange={setEditOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Edit Animal Profile</DialogTitle></DialogHeader>
          <form onSubmit={handleUpdate} className="space-y-3">
            <div className="space-y-1.5">
              <Label>Display Name</Label>
              <Input value={editName} onChange={(e) => setEditName(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Breed</Label>
              <Input value={editBreed} onChange={(e) => setEditBreed(e.target.value)} />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setEditOpen(false)}>Cancel</Button>
              <Button type="submit" className="bg-forest text-white">Save</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={itvOpen} onOpenChange={setItvOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Record Intervention</DialogTitle></DialogHeader>
          <form onSubmit={handleCreateIntervention} className="space-y-3">
            <div className="space-y-1.5">
              <Label>Intervention Type *</Label>
              <Input required value={itvType} onChange={(e) => setItvType(e.target.value)} placeholder="e.g. Post-calving clinical exam" />
            </div>
            <div className="space-y-1.5">
              <Label>Clinical Reason *</Label>
              <Textarea required value={itvReason} onChange={(e) => setItvReason(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Outcome</Label>
              <Input value={itvOutcome} onChange={(e) => setItvOutcome(e.target.value)} />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setItvOpen(false)}>Cancel</Button>
              <Button type="submit" className="bg-forest text-white">Record</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={transferOpen} onOpenChange={setTransferOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Initiate Animal Transfer</DialogTitle></DialogHeader>
          <form onSubmit={handleInitiateTransfer} className="space-y-3">
            <div className="space-y-1.5">
              <Label>Destination Farm UUID *</Label>
              <Input required value={toFarmId} onChange={(e) => setToFarmId(e.target.value)} placeholder="UUID" />
            </div>
            <div className="space-y-1.5">
              <Label>Notes</Label>
              <Textarea value={transferNotes} onChange={(e) => setTransferNotes(e.target.value)} />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setTransferOpen(false)}>Cancel</Button>
              <Button type="submit" className="bg-forest text-white">Initiate</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={deathOpen} onOpenChange={setDeathOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Report Animal Death</DialogTitle></DialogHeader>
          <form onSubmit={handleReportDeath} className="space-y-3">
            <div className="space-y-1.5">
              <Label>Date &amp; Time *</Label>
              <Input type="datetime-local" required value={deathDate} onChange={(e) => setDeathDate(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Note</Label>
              <Textarea value={deathNote} onChange={(e) => setDeathNote(e.target.value)} />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDeathOpen(false)}>Cancel</Button>
              <Button type="submit" variant="destructive">Report Death</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
