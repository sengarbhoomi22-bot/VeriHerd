"use client";

import React from "react";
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
import type { ReproductiveStatus, Species } from "@/types";

const BREEDS_BY_SPECIES: Record<Species, string[]> = {
  Cow: [
    "Gir",
    "Sahiwal",
    "Red Sindhi",
    "Holstein Friesian crossbred",
    "Jersey crossbred",
  ],
  Buffalo: ["Murrah buffalo", "Mehsana buffalo"],
};

const addAnimalSchema = z.object({
  name: z.string().trim().min(2, "Please enter the animal's name (min 2 chars)."),
  earTagId: z
    .string()
    .trim()
    .min(6, "Ear tag ID must be at least 6 characters.")
    .max(16, "Ear tag ID must be 16 characters or fewer."),
  species: z.enum(["Cow", "Buffalo"]),
  breed: z.string().min(2, "Select a breed."),
  ageMonths: z.coerce
    .number()
    .int()
    .min(1, "Age must be at least 1 month.")
    .max(300, "Enter a realistic age in months."),
  farmId: z.string().min(1, "Select a member farm."),
  reproductiveStatus: z.enum([
    "Pregnant",
    "Inseminated (Awaiting Check)",
    "Open / Cycling",
    "Post-Calving",
    "Under Recovery",
    "Dry Period",
    "Not Recorded",
  ]),
  housingPen: z.string().trim().min(1, "Specify pen or stall identifier."),
  coatColor: z.string().trim().min(2, "Specify coat color."),
  weightKg: z.string().optional(),
  bodyConditionNote: z.string().optional(),
});

type AddAnimalFormValues = z.infer<typeof addAnimalSchema>;

interface AddAnimalDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function AddAnimalDialog({ open, onOpenChange }: AddAnimalDialogProps) {
  const { farms, addAnimal } = useVeriHerd();

  const {
    register,
    handleSubmit,
    watch,
    reset,
    setValue,
    formState: { errors },
  } = useForm<AddAnimalFormValues>({
    resolver: zodResolver(addAnimalSchema),
    defaultValues: {
      name: "",
      earTagId: "",
      species: "Cow",
      breed: "Gir",
      ageMonths: 48,
      farmId: farms[0]?.id ?? "farm-01",
      reproductiveStatus: "Open / Cycling",
      housingPen: "Pen A-4",
      coatColor: "Red & White",
      weightKg: "",
      bodyConditionNote: "",
    },
  });

  const selectedSpecies = watch("species");
  const availableBreeds = BREEDS_BY_SPECIES[selectedSpecies];

  const onSubmit = (values: AddAnimalFormValues) => {
    const dob = new Date("2026-12-23T00:00:00Z");
    dob.setMonth(dob.getMonth() - values.ageMonths);
    const parsedWeight = values.weightKg ? Number(values.weightKg) : null;

    const created = addAnimal({
      name: values.name,
      earTagId: values.earTagId,
      species: values.species,
      breed: values.breed,
      sex: "Female",
      dateOfBirth: dob.toISOString().slice(0, 10),
      ageMonths: values.ageMonths,
      farmId: values.farmId,
      reproductiveStatus: values.reproductiveStatus as ReproductiveStatus,
      lactationNumber: null,
      welfareTier: "Provisional",
      lastVetCheck: null,
      lastVetName: null,
      verificationStatus: "Unverified",
      bodyConditionNote: values.bodyConditionNote?.trim() || null,
      lifecycleStatus:
        values.reproductiveStatus === "Under Recovery" ? "Under Care" : "Active",
      coatColor: values.coatColor,
      weightKg:
        parsedWeight && !Number.isNaN(parsedWeight) && parsedWeight > 0
          ? parsedWeight
          : null,
      housingPen: values.housingPen,
    });

    toast.success(`Registered ${created.name} (${created.id})`, {
      description: "Marked Unverified until first veterinary check is signed.",
    });
    reset();
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>Register New Animal</DialogTitle>
          <DialogDescription>
            Creates a lifetime profile linked to a member farm. Newly added animals start as Unverified / Provisional until a veterinarian signs the baseline check.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="animal-name">Animal Name *</Label>
              <Input
                id="animal-name"
                placeholder="e.g., Kamali"
                {...register("name")}
              />
              {errors.name && (
                <p className="text-[11px] text-red-muted">{errors.name.message}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ear-tag">Ear Tag ID (INAPH / 12-digit) *</Label>
              <Input
                id="ear-tag"
                placeholder="e.g., 350014889910"
                {...register("earTagId")}
              />
              {errors.earTagId && (
                <p className="text-[11px] text-red-muted">{errors.earTagId.message}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="species">Species *</Label>
              <select
                id="species"
                {...register("species", {
                  onChange: (e) => {
                    const next = e.target.value as Species;
                    setValue("breed", BREEDS_BY_SPECIES[next][0]);
                  },
                })}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/40"
              >
                <option value="Cow">Cow</option>
                <option value="Buffalo">Buffalo</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="breed">Breed *</Label>
              <select
                id="breed"
                {...register("breed")}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/40"
              >
                {availableBreeds.map((b) => (
                  <option key={b} value={b}>
                    {b}
                  </option>
                ))}
              </select>
              {errors.breed && (
                <p className="text-[11px] text-red-muted">{errors.breed.message}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="farmId">Member Farm *</Label>
              <select
                id="farmId"
                {...register("farmId")}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/40"
              >
                {farms.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} ({f.district})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ageMonths">Approx. Age (months) *</Label>
              <Input
                id="ageMonths"
                type="number"
                min={1}
                max={300}
                {...register("ageMonths")}
              />
              {errors.ageMonths && (
                <p className="text-[11px] text-red-muted">{errors.ageMonths.message}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="reproStatus">Current Reproductive Status *</Label>
              <select
                id="reproStatus"
                {...register("reproductiveStatus")}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 py-1.5 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-ring/40"
              >
                <option value="Open / Cycling">Open / Cycling</option>
                <option value="Pregnant">Pregnant</option>
                <option value="Inseminated (Awaiting Check)">
                  Inseminated (Awaiting Check)
                </option>
                <option value="Post-Calving">Post-Calving</option>
                <option value="Under Recovery">Under Recovery</option>
                <option value="Dry Period">Dry Period</option>
                <option value="Not Recorded">Not Recorded</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="housingPen">Housing Pen / Stall *</Label>
              <Input
                id="housingPen"
                placeholder="e.g., Pen A-4"
                {...register("housingPen")}
              />
              {errors.housingPen && (
                <p className="text-[11px] text-red-muted">{errors.housingPen.message}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="coatColor">Coat Color *</Label>
              <Input
                id="coatColor"
                placeholder="e.g., Reddish brown"
                {...register("coatColor")}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="weightKg">Weight (kg, optional)</Label>
              <Input
                id="weightKg"
                type="number"
                placeholder="Leave blank if not weighed"
                {...register("weightKg")}
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="bodyConditionNote">Observation Note (optional)</Label>
            <Textarea
              id="bodyConditionNote"
              rows={2}
              placeholder="Manually recorded intake notes (non-diagnostic)."
              {...register("bodyConditionNote")}
            />
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
            >
              Cancel
            </Button>
            <Button type="submit">Save Animal Record</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
