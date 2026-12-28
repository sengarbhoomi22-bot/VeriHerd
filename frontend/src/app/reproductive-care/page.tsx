"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { HeartPulse, Plus, CheckCircle2, AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import {
  formatDate,
  formatDynamicStatusLabel,
  formatSpeciesLabel,
  useLanguage,
  useTranslations,
} from "@/i18n";
import { useAuth } from "@/contexts/auth-context";
import { ApiError } from "@/lib/api-client";
import { vatasaraApi } from "@/services/vatasara-api";
import type {
  AnimalResponse,
  ComplicationCategoryResponse,
  ComplicationResponse,
  ReproductiveEventResponse,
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

export default function ReproductiveCarePage() {
  const { selectedFarmId, selectedFarmRole } = useAuth();
  const t = useTranslations();
  const tRef = useRef(t);
  useEffect(() => {
    tRef.current = t;
  }, [t]);
  const { language } = useLanguage();
  const [animals, setAnimals] = useState<AnimalResponse[]>([]);
  const [selectedAnimalId, setSelectedAnimalId] = useState<string>("");
  const [events, setEvents] = useState<ReproductiveEventResponse[]>([]);
  const [categories, setCategories] = useState<ComplicationCategoryResponse[]>([]);
  const [complicationsByEvent, setComplicationsByEvent] = useState<
    Record<string, ComplicationResponse[]>
  >({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<
    { kind: "api"; detail: string } | { kind: "loadContext" } | null
  >(null);
  const errorMessage =
    error === null
      ? null
      : error.kind === "api"
      ? error.detail
      : t.reproductiveCare.failedToLoadContext;

  // New event form
  const [eventType, setEventType] = useState<
    "service_ai" | "pregnancy_check" | "calving" | "complication"
  >("service_ai");
  const [occurredAt, setOccurredAt] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // New complication dialog (H-3)
  const [compEventId, setCompEventId] = useState<string | null>(null);
  const [compCategoryId, setCompCategoryId] = useState<string>("");
  const [compSeverity, setCompSeverity] = useState<
    "mild" | "moderate" | "severe" | "unknown"
  >("moderate");
  const [compDescription, setCompDescription] = useState("");
  const [compSubmitting, setCompSubmitting] = useState(false);

  const canWrite =
    selectedFarmRole === "owner" ||
    selectedFarmRole === "farmer" ||
    selectedFarmRole === "veterinarian";
  const isVet = selectedFarmRole === "veterinarian";

  // H-1: Clear farm-scoped selection & dependent state immediately on farm change
  useEffect(() => {
    setAnimals([]);
    setSelectedAnimalId("");
    setEvents([]);
    setComplicationsByEvent({});
    setNotes("");
    setOccurredAt("");
    setCompEventId(null);
    setCompDescription("");
    setError(null);
  }, [selectedFarmId]);

  const loadFarmAnimals = useCallback(
    async (signal?: AbortSignal) => {
      if (!selectedFarmId) return;
      setLoading(true);
      setError(null);
      try {
        const [aRes, cRes] = await Promise.all([
          vatasaraApi.animals.listForFarm(
            selectedFarmId,
            { limit: 100, offset: 0 },
            signal
          ),
          vatasaraApi.reproduction.listComplicationCategories(
            { limit: 50, offset: 0 },
            signal
          ),
        ]);
        if (signal?.aborted) return;
        setAnimals(aRes.items);
        setCategories(cRes.items);
        setSelectedAnimalId((prev) =>
          prev && aRes.items.some((a) => a.id === prev)
            ? prev
            : aRes.items[0]?.id ?? ""
        );
        if (cRes.items.length > 0) {
          setCompCategoryId((prev) =>
            prev && cRes.items.some((c) => c.id === prev)
              ? prev
              : cRes.items[0].id
          );
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(
          err instanceof ApiError
            ? { kind: "api", detail: err.detail }
            : { kind: "loadContext" }
        );
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [selectedFarmId]
  );

  const loadAnimalEvents = useCallback(
    async (animalId: string, signal?: AbortSignal) => {
      if (!animalId) {
        setEvents([]);
        setComplicationsByEvent({});
        return;
      }
      try {
        const evRes = await vatasaraApi.reproduction.listEvents(
          animalId,
          { limit: 50, offset: 0 },
          signal
        );
        if (signal?.aborted) return;
        setEvents(evRes.items);
        const compEntries = await Promise.all(
          evRes.items.slice(0, 15).map(async (ev) => {
            const c = await vatasaraApi.reproduction.listComplications(
              ev.id,
              signal
            );
            return [ev.id, c.items] as const;
          })
        );
        if (!signal?.aborted) {
          setComplicationsByEvent(Object.fromEntries(compEntries));
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        toast.error(
          err instanceof ApiError
            ? err.detail
            : tRef.current.reproductiveCare.failedToLoadEvents
        );
      }
    },
    []
  );

  useEffect(() => {
    const ac = new AbortController();
    void loadFarmAnimals(ac.signal);
    return () => ac.abort();
  }, [loadFarmAnimals]);

  useEffect(() => {
    if (!selectedAnimalId) return;
    const ac = new AbortController();
    void loadAnimalEvents(selectedAnimalId, ac.signal);
    return () => ac.abort();
  }, [loadAnimalEvents, selectedAnimalId]);

  const handleCreateEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedAnimalId || !occurredAt || submitting) return;
    setSubmitting(true);
    try {
      await vatasaraApi.reproduction.createEvent(selectedAnimalId, {
        event_type: eventType,
        occurred_at: new Date(occurredAt).toISOString(),
        notes: notes.trim() || null,
      });
      toast.success(t.reproductiveCare.eventRecorded);
      setNotes("");
      await loadAnimalEvents(selectedAnimalId);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.reproductiveCare.failedToRecord
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerifyEvent = async (
    ev: ReproductiveEventResponse,
    status: "verified" | "flagged"
  ) => {
    try {
      await vatasaraApi.reproduction.verifyEvent(ev.id, {
        version: ev.version,
        vet_verification_status: status,
      });
      toast.success(`${t.reproductiveCare.eventMarked} ${status}`);
      await loadAnimalEvents(selectedAnimalId);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.reproductiveCare.failedToVerify
      );
    }
  };

  const handleOpenRecovery = async (eventId: string) => {
    const dueDate = new Date(Date.now() + 7 * 86400 * 1000)
      .toISOString()
      .slice(0, 10);
    try {
      await vatasaraApi.recovery.openCase(eventId, { due_date: dueDate });
      toast.success(t.reproductiveCare.recoveryCaseOpened);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.reproductiveCare.unableToOpenRecovery
      );
    }
  };

  const handleCreateComplication = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!compEventId || !compCategoryId || compSubmitting) return;
    setCompSubmitting(true);
    try {
      await vatasaraApi.reproduction.createComplication(compEventId, {
        category_id: compCategoryId,
        severity: compSeverity,
        description: compDescription.trim() || null,
      });
      toast.success(t.reproductiveCare.complicationRecorded);
      setCompEventId(null);
      setCompDescription("");
      await loadAnimalEvents(selectedAnimalId);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.reproductiveCare.failedToRecordComplication
      );
    } finally {
      setCompSubmitting(false);
    }
  };

  const handleVerifyComplication = async (
    complicationId: string,
    approved: boolean
  ) => {
    try {
      await vatasaraApi.reproduction.verifyComplication(complicationId, {
        vet_approved_category: approved,
      });
      toast.success(
        approved
          ? t.reproductiveCare.categoryApproved
          : t.reproductiveCare.approvalRemoved
      );
      await loadAnimalEvents(selectedAnimalId);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.detail : t.reproductiveCare.failedToVerifyComplication
      );
    }
  };

  if (!selectedFarmId) return <EmptyFarmState />;
  if (loading && animals.length === 0)
    return <LoadingState label={t.reproductiveCare.loadingBreedingRecords} />;

  return (
    <div className="space-y-4">
      {errorMessage && (
        <ErrorState message={errorMessage} onRetry={() => void loadFarmAnimals()} />
      )}

      <Card className="border-border bg-white">
        <CardContent className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-charcoal flex items-center gap-2">
              <HeartPulse className="h-4 w-4 text-forest" />
              {t.reproductiveCare.animalTimeline}
            </h2>
            <p className="text-xs text-muted-foreground">
              {t.reproductiveCare.manualVerifiedRecords}
            </p>
          </div>
          <Select value={selectedAnimalId} onValueChange={setSelectedAnimalId}>
            <SelectTrigger className="w-full sm:w-72 text-xs">
              <SelectValue placeholder={t.reproductiveCare.selectAnimal} />
            </SelectTrigger>
            <SelectContent>
              {animals.map((a) => (
                <SelectItem key={a.id} value={a.id}>
                  {a.display_name || a.pashu_aadhaar_tag || a.id.slice(0, 8)} (
                  {formatSpeciesLabel(a.species, t)})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="border-border bg-white">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm flex items-center gap-1.5">
              <Plus className="h-4 w-4 text-forest" />
              {t.reproductiveCare.recordEvent}
            </CardTitle>
          </CardHeader>
          <CardContent>
            {!canWrite ? (
              <PermissionNotice
                requiredRole="owner, farmer, or veterinarian"
                currentRole={selectedFarmRole}
              />
            ) : !selectedAnimalId ? (
              <p className="text-xs text-muted-foreground">
                {t.reproductiveCare.registerAnimalFirst}
              </p>
            ) : (
              <form onSubmit={handleCreateEvent} className="space-y-3">
                <div className="space-y-1.5">
                  <Label>{t.reproductiveCare.eventType}</Label>
                  <Select
                    value={eventType}
                    onValueChange={(v) => setEventType(v as typeof eventType)}
                  >
                    <SelectTrigger className="text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="service_ai">{t.reproductiveCare.serviceAi}</SelectItem>
                      <SelectItem value="pregnancy_check">
                        {t.reproductiveCare.pregnancyCheck}
                      </SelectItem>
                      <SelectItem value="calving">{t.reproductiveCare.calving}</SelectItem>
                      <SelectItem value="complication">{t.reproductiveCare.complicationEvent}</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>{t.reproductiveCare.occurredAt}</Label>
                  <Input
                    type="datetime-local"
                    required
                    value={occurredAt}
                    onChange={(e) => setOccurredAt(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>{t.reproductiveCare.notes}</Label>
                  <Textarea
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder={t.reproductiveCare.observedDetails}
                    rows={3}
                  />
                </div>
                <Button
                  type="submit"
                  size="sm"
                  className="w-full bg-forest text-white"
                  disabled={submitting}
                >
                  {submitting ? t.reproductiveCare.saving : t.reproductiveCare.recordEventButton}
                </Button>
              </form>
            )}
          </CardContent>
        </Card>

        <Card className="border-border bg-white lg:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">
              {t.reproductiveCare.recordedEvents} ({events.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {events.length === 0 ? (
              <p className="text-xs text-muted-foreground py-6 text-center">
                {t.reproductiveCare.noEventsRecorded}
              </p>
            ) : (
              events.map((ev) => {
                const comps = complicationsByEvent[ev.id] ?? [];
                return (
                  <div
                    key={ev.id}
                    className="rounded-md border border-border p-3 text-xs space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-semibold capitalize text-charcoal">
                          {formatDynamicStatusLabel(ev.event_type, t)}
                        </span>
                        <span className="text-muted-foreground ml-2">
                          {formatDate(ev.occurred_at, language, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant="outline" className="text-[10px]">
                          {formatDynamicStatusLabel(ev.vet_verification_status, t)}
                        </Badge>
                        {isVet &&
                          ev.vet_verification_status === "not_verified" && (
                            <>
                              <Button
                                size="sm"
                                variant="outline"
                                className="h-6 text-[11px]"
                                onClick={() =>
                                  void handleVerifyEvent(ev, "verified")
                                }
                              >
                                <CheckCircle2 className="h-3 w-3 mr-1 text-forest" />
                                {t.reproductiveCare.verify}
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                className="h-6 text-[11px]"
                                onClick={() =>
                                  void handleVerifyEvent(ev, "flagged")
                                }
                              >
                                <AlertTriangle className="h-3 w-3 mr-1 text-amber-muted" />
                                {t.reproductiveCare.flag}
                              </Button>
                            </>
                          )}
                        {canWrite && categories.length > 0 && (
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-6 text-[11px]"
                            onClick={() => setCompEventId(ev.id)}
                          >
                            {t.reproductiveCare.addComplication}
                          </Button>
                        )}
                        {canWrite && (
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-6 text-[11px] text-forest"
                            onClick={() => void handleOpenRecovery(ev.id)}
                          >
                            {t.reproductiveCare.openRecovery}
                          </Button>
                        )}
                      </div>
                    </div>
                    {ev.notes && (
                      <p className="text-muted-foreground">{ev.notes}</p>
                    )}
                    {comps.length > 0 && (
                      <div className="pl-3 border-l-2 border-mustard space-y-1.5">
                        {comps.map((c) => {
                          const cat = categories.find(
                            (x) => x.id === c.category_id
                          );
                          return (
                            <div
                              key={c.id}
                              className="flex flex-wrap items-center justify-between gap-2 text-[11px]"
                            >
                              <span className="text-charcoal/90">
                                {t.reproductiveCare.complication}:{" "}
                                <strong>
                                  {cat?.label || c.category_id.slice(0, 8)}
                                </strong>{" "}
                                · {t.reproductiveCare.severity}: {formatDynamicStatusLabel(c.severity, t)} ·{" "}
                                {c.description || t.reproductiveCare.noDescription}
                              </span>
                              <div className="flex items-center gap-1.5">
                                <Badge variant="outline" className="text-[10px]">
                                  {c.vet_approved_category
                                    ? t.reproductiveCare.vetApproved
                                    : t.reproductiveCare.pendingVetApproval}
                                </Badge>
                                {isVet && !c.vet_approved_category && (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    className="h-5 text-[10px] px-2"
                                    onClick={() =>
                                      void handleVerifyComplication(c.id, true)
                                    }
                                  >
                                    {t.reproductiveCare.approveVet}
                                  </Button>
                                )}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>
      </div>

      {/* Record Complication Dialog (H-3) */}
      <Dialog
        open={compEventId !== null}
        onOpenChange={(open) => {
          if (!open) setCompEventId(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.reproductiveCare.recordComplication}</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleCreateComplication} className="space-y-3">
            <div className="space-y-1.5">
              <Label>{t.reproductiveCare.complicationCategory}</Label>
              <Select value={compCategoryId} onValueChange={setCompCategoryId}>
                <SelectTrigger className="text-xs">
                  <SelectValue placeholder={t.reproductiveCare.selectCategory} />
                </SelectTrigger>
                <SelectContent>
                  {categories.map((cat) => (
                    <SelectItem key={cat.id} value={cat.id}>
                      {cat.label} ({cat.group_name})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>{t.reproductiveCare.severity}</Label>
              <Select
                value={compSeverity}
                onValueChange={(v) => setCompSeverity(v as typeof compSeverity)}
              >
                <SelectTrigger className="text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="mild">{t.reproductiveCare.mild}</SelectItem>
                  <SelectItem value="moderate">{t.reproductiveCare.moderate}</SelectItem>
                  <SelectItem value="severe">{t.reproductiveCare.severe}</SelectItem>
                  <SelectItem value="unknown">{t.reproductiveCare.unknown}</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>{t.reproductiveCare.description}</Label>
              <Textarea
                value={compDescription}
                onChange={(e) => setCompDescription(e.target.value)}
                placeholder={t.reproductiveCare.clinicalObservations}
                rows={3}
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setCompEventId(null)}
              >
                {t.reproductiveCare.cancel}
              </Button>
              <Button
                type="submit"
                className="bg-forest text-white"
                disabled={compSubmitting || !compCategoryId}
              >
                {compSubmitting ? t.reproductiveCare.saving : t.reproductiveCare.recordComplicationButton}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
