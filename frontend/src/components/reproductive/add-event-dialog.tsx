"use client";

import React, { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { toast } from "sonner";
import type { ReproductiveEventType } from "@/types";

const eventSchema = z.object({
  animalId: z.string().min(1, "Select an animal."),
  eventType: z.enum([
    "Artificial Insemination",
    "Pregnancy Confirmation",
    "Calving",
    "Complication",
    "Recovery Case",
    "Veterinary Follow-up",
  ]),
  eventDate: z.string().min(1, "Date is required."),
  title: z.string().trim().min(4, "Provide a concise event summary."),
  notes: z.string().trim().min(6, "Add a brief factual note (non-diagnostic)."),
  recordedBy: z.string().trim().min(2, "Enter recorder name."),
  verificationStatus: z.enum(["Verified", "Pending Review", "Unverified"]),
  // Optional fields by type
  sireOrBullCode: z.string().optional(),
  aiTechnician: z.string().optional(),
  pregnancyResult: z
    .enum(["Confirmed Pregnant", "Open / Negative", "Inconclusive"])
    .optional(),
  estimatedDueDate: z.string().optional(),
  calvingOutcome: z
    .enum(["Normal Unassisted", "Assisted", "Twin Birth", "Stillbirth"])
    .optional(),
  calfSex: z.enum(["Female", "Male"]).optional(),
  complicationCategory: z
    .enum([
      "Retained Placenta",
      "Dystocia Follow-up",
      "Delayed Involution",
      "Post-Partum Fever Observation",
      "Calving Injury Observation",
      "Other Clinical Observation",
    ])
    .optional(),
  severity: z.enum(["Low", "Moderate", "High"]).optional(),
  veterinarianName: z.string().optional(),
  followUpDueDate: z.string().optional(),
  createRecoveryCase: z.boolean().optional(),
});

type EventFormValues = z.infer<typeof eventSchema>;

interface AddEventDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  defaultAnimalId?: string;
  defaultEventType?: ReproductiveEventType;
}

export function AddEventDialog({
  open,
  onOpenChange,
  defaultAnimalId,
  defaultEventType = "Artificial Insemination",
}: AddEventDialogProps) {
  const { animals, veterinarians, addReproductiveEvent, activeRole } = useVeriHerd();

  const {
    register,
    handleSubmit,
    watch,
    reset,
    formState: { errors },
  } = useForm<EventFormValues>({
    resolver: zodResolver(eventSchema),
    defaultValues: {
      animalId: defaultAnimalId ?? animals[0]?.id ?? "VH-ANM-1001",
      eventType: defaultEventType,
      eventDate: "2026-12-23",
      title: "",
      notes: "",
      recordedBy: activeRole === "Veterinarian" ? "Dr. Meenakshi Patel" : "Ananya Sharma",
      verificationStatus: activeRole === "Veterinarian" ? "Verified" : "Pending Review",
      pregnancyResult: "Confirmed Pregnant",
      calvingOutcome: "Normal Unassisted",
      calfSex: "Female",
      complicationCategory: "Retained Placenta",
      severity: "Moderate",
      veterinarianName: veterinarians[0]?.name ?? "Dr. Meenakshi Patel",
      createRecoveryCase: false,
    },
  });

  useEffect(() => {
    if (open) {
      reset({
        animalId: defaultAnimalId ?? animals[0]?.id ?? "VH-ANM-1001",
        eventType: defaultEventType,
        eventDate: "2026-12-23",
        title: "",
        notes: "",
        recordedBy: activeRole === "Veterinarian" ? "Dr. Meenakshi Patel" : "Ananya Sharma",
        verificationStatus: activeRole === "Veterinarian" ? "Verified" : "Pending Review",
        pregnancyResult: "Confirmed Pregnant",
        calvingOutcome: "Normal Unassisted",
        calfSex: "Female",
        complicationCategory: "Retained Placenta",
        severity: "Moderate",
        veterinarianName: veterinarians[0]?.name ?? "Dr. Meenakshi Patel",
        createRecoveryCase: defaultEventType === "Recovery Case",
      });
    }
  }, [open, defaultAnimalId, defaultEventType, animals, veterinarians, activeRole, reset]);

  const eventType = watch("eventType");

  const onSubmit = (values: EventFormValues) => {
    const animal = animals.find((a) => a.id === values.animalId);
    if (!animal) return;

    const evidenceSource =
      values.verificationStatus === "Verified" ? "Verified" : "Manually recorded";

    const created = addReproductiveEvent(
      {
        animalId: values.animalId,
        farmId: animal.farmId,
        eventType: values.eventType,
        eventDate: values.eventDate,
        recordedBy: values.recordedBy,
        evidenceSource,
        verificationStatus: values.verificationStatus,
        title: values.title,
        notes: values.notes,
        sireOrBullCode: values.sireOrBullCode || undefined,
        aiTechnician: values.aiTechnician || undefined,
        pregnancyResult:
          values.eventType === "Pregnancy Confirmation"
            ? values.pregnancyResult
            : undefined,
        estimatedDueDate: values.estimatedDueDate || undefined,
        calvingOutcome:
          values.eventType === "Calving" ? values.calvingOutcome : undefined,
        calfSex: values.eventType === "Calving" ? values.calfSex : undefined,
        complicationCategory:
          values.eventType === "Complication" || values.eventType === "Recovery Case"
            ? values.complicationCategory
            : undefined,
        severity:
          values.eventType === "Complication" || values.eventType === "Recovery Case"
            ? values.severity
            : undefined,
        veterinarianName: values.veterinarianName || undefined,
        followUpDueDate: values.followUpDueDate || undefined,
      },
      {
        createRecoveryCase:
          values.eventType === "Recovery Case" ||
          (values.eventType === "Complication" && Boolean(values.createRecoveryCase)),
        scheduleFollowUpDate: values.followUpDueDate || undefined,
      }
    );

    toast.success(`Logged ${created.eventType} (${created.id})`, {
      description: `Linked to ${animal.name} (${animal.id}). Verification: ${created.verificationStatus}.`,
    });
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>Record Reproductive Care Event</DialogTitle>
          <DialogDescription>
            Records are strictly observational and linked to an Animal ID. VeriHerd does not generate automated diagnoses or prescribe treatments.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="ev-animal">Animal *</Label>
              <select
                id="ev-animal"
                {...register("animalId")}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-xs focus:border-primary focus:outline-none"
              >
                {animals.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.id}) — {a.breed}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ev-type">Event Type *</Label>
              <select
                id="ev-type"
                {...register("eventType")}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-xs focus:border-primary focus:outline-none"
              >
                <option value="Artificial Insemination">Artificial Insemination</option>
                <option value="Pregnancy Confirmation">Pregnancy Confirmation</option>
                <option value="Calving">Calving</option>
                <option value="Complication">Complication Observation</option>
                <option value="Recovery Case">Open Recovery Case</option>
                <option value="Veterinary Follow-up">Veterinary Follow-up</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ev-date">Event Date *</Label>
              <Input id="ev-date" type="date" {...register("eventDate")} />
              {errors.eventDate && (
                <p className="text-[11px] text-red-muted">{errors.eventDate.message}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ev-verify">Verification Status *</Label>
              <select
                id="ev-verify"
                {...register("verificationStatus")}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-xs focus:border-primary focus:outline-none"
              >
                <option value="Pending Review">Pending Review</option>
                <option value="Unverified">Unverified (Manual Entry)</option>
                <option value="Verified">Verified (Vet Signed)</option>
              </select>
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="ev-title">Summary Title *</Label>
            <Input
              id="ev-title"
              placeholder="e.g., First-service AI with certified Gir straw"
              {...register("title")}
            />
            {errors.title && (
              <p className="text-[11px] text-red-muted">{errors.title.message}</p>
            )}
          </div>

          {/* Conditional Event-Specific Fields */}
          {eventType === "Artificial Insemination" && (
            <div className="grid gap-3 sm:grid-cols-2 rounded-lg border border-border bg-[#FAFAF6] p-3">
              <div className="space-y-1.5">
                <Label htmlFor="sire">Sire / Bull Straw Code</Label>
                <Input id="sire" placeholder="e.g., IND-GIR-0912" {...register("sireOrBullCode")} />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="ait">AI Technician</Label>
                <Input id="ait" placeholder="Name / Certification ID" {...register("aiTechnician")} />
              </div>
            </div>
          )}

          {eventType === "Pregnancy Confirmation" && (
            <div className="grid gap-3 sm:grid-cols-2 rounded-lg border border-border bg-[#FAFAF6] p-3">
              <div className="space-y-1.5">
                <Label htmlFor="preg-res">Confirmation Result</Label>
                <select
                  id="preg-res"
                  {...register("pregnancyResult")}
                  className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-xs"
                >
                  <option value="Confirmed Pregnant">Confirmed Pregnant</option>
                  <option value="Open / Negative">Open / Negative</option>
                  <option value="Inconclusive">Inconclusive</option>
                </select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="due-date">Estimated Calving Date</Label>
                <Input id="due-date" type="date" {...register("estimatedDueDate")} />
              </div>
            </div>
          )}

          {eventType === "Calving" && (
            <div className="grid gap-3 sm:grid-cols-2 rounded-lg border border-border bg-[#FAFAF6] p-3">
              <div className="space-y-1.5">
                <Label htmlFor="calv-out">Calving Outcome</Label>
                <select
                  id="calv-out"
                  {...register("calvingOutcome")}
                  className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-xs"
                >
                  <option value="Normal Unassisted">Normal Unassisted</option>
                  <option value="Assisted">Assisted</option>
                  <option value="Twin Birth">Twin Birth</option>
                  <option value="Stillbirth">Stillbirth</option>
                </select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="calf-sex">Calf Sex</Label>
                <select
                  id="calf-sex"
                  {...register("calfSex")}
                  className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-xs"
                >
                  <option value="Female">Female</option>
                  <option value="Male">Male (route to CalfCare)</option>
                </select>
              </div>
            </div>
          )}

          {(eventType === "Complication" || eventType === "Recovery Case") && (
            <div className="space-y-3 rounded-lg border border-border bg-[#FAFAF6] p-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="comp-cat">Observation Category</Label>
                  <select
                    id="comp-cat"
                    {...register("complicationCategory")}
                    className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-xs"
                  >
                    <option value="Retained Placenta">Retained Placenta</option>
                    <option value="Dystocia Follow-up">Dystocia Follow-up</option>
                    <option value="Delayed Involution">Delayed Involution</option>
                    <option value="Post-Partum Fever Observation">Post-Partum Fever Observation</option>
                    <option value="Calving Injury Observation">Calving Injury Observation</option>
                    <option value="Other Clinical Observation">Other Clinical Observation</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="severity">Monitoring Priority</Label>
                  <select
                    id="severity"
                    {...register("severity")}
                    className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-xs"
                  >
                    <option value="Low">Low</option>
                    <option value="Moderate">Moderate</option>
                    <option value="High">High</option>
                  </select>
                </div>
              </div>
              {eventType === "Complication" && (
                <label className="flex items-center gap-2 text-xs text-charcoal cursor-pointer">
                  <input
                    type="checkbox"
                    {...register("createRecoveryCase")}
                    className="h-4 w-4 rounded border-input accent-forest"
                  />
                  Automatically open a linked Recovery Case for follow-up tracking
                </label>
              )}
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-1.5">
              <Label htmlFor="recordedBy">Recorded By *</Label>
              <Input id="recordedBy" {...register("recordedBy")} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="vetName">Assigned Vet</Label>
              <select
                id="vetName"
                {...register("veterinarianName")}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-xs"
              >
                {veterinarians.map((v) => (
                  <option key={v.id} value={v.name}>
                    {v.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="fu-date">Schedule Follow-up</Label>
              <Input id="fu-date" type="date" {...register("followUpDueDate")} />
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="ev-notes">Factual Care Notes *</Label>
            <Textarea
              id="ev-notes"
              rows={3}
              placeholder="Describe observed facts, timing, and care actions taken. Do not record automated diagnoses."
              {...register("notes")}
            />
            {errors.notes && (
              <p className="text-[11px] text-red-muted">{errors.notes.message}</p>
            )}
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit">Save Event</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
