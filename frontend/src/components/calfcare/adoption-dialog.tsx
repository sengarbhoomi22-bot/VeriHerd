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
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { toast } from "sonner";
import type { MaleCalf } from "@/types";

const adoptionSchema = z.object({
  applicantName: z.string().trim().min(2, "Enter full applicant name."),
  organization: z.string().trim().min(2, "Enter gaushala, farm, or organization."),
  location: z.string().trim().min(2, "Enter village/city and state."),
  phone: z.string().trim().min(8, "Enter a valid contact phone number."),
  intendedPurpose: z.enum([
    "Natural Breeding / Draft Work",
    "Gaushala / Sanctuary Care",
    "Smallholder Companion & Draft",
    "Educational / Research Farm",
  ]),
  pledgeConfirmed: z.boolean().refine((val) => val === true, {
    message: "You must confirm the responsible non-commercial care pledge.",
  }),
});

type AdoptionFormValues = z.infer<typeof adoptionSchema>;

interface AdoptionDialogProps {
  calf: MaleCalf | null;
  onClose: () => void;
}

export function AdoptionDialog({ calf, onClose }: AdoptionDialogProps) {
  const { submitAdoptionApplication } = useVeriHerd();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<AdoptionFormValues>({
    resolver: zodResolver(adoptionSchema),
    defaultValues: {
      applicantName: "",
      organization: "",
      location: "",
      phone: "",
      intendedPurpose: "Gaushala / Sanctuary Care",
      pledgeConfirmed: false,
    },
  });

  if (!calf) return null;

  const onSubmit = (values: AdoptionFormValues) => {
    const app = submitAdoptionApplication({
      calfId: calf.id,
      applicantName: values.applicantName,
      organization: values.organization,
      location: values.location,
      phone: values.phone,
      intendedPurpose: values.intendedPurpose,
      shelterVerified: false,
    });
    toast.success(`Adoption application submitted (${app.id})`, {
      description: `Calf ${calf.name} updated to "Application received" for cooperative review.`,
    });
    reset();
    onClose();
  };

  return (
    <Dialog open={Boolean(calf)} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Apply to Adopt {calf.name}</DialogTitle>
          <DialogDescription>
            {calf.id} · {calf.breed} ({calf.species}) · Non-commercial responsible care placement only.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="app-name">Applicant Name *</Label>
              <Input
                id="app-name"
                placeholder="e.g., Rameshbhai Desai"
                {...register("applicantName")}
              />
              {errors.applicantName && (
                <p className="text-[11px] text-red-muted">
                  {errors.applicantName.message}
                </p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="app-phone">Contact Phone *</Label>
              <Input
                id="app-phone"
                placeholder="+91 98250 XXXXX"
                {...register("phone")}
              />
              {errors.phone && (
                <p className="text-[11px] text-red-muted">{errors.phone.message}</p>
              )}
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="app-org">Gaushala / Farm / Organization *</Label>
            <Input
              id="app-org"
              placeholder="e.g., Shree Kisan Gaushala Trust"
              {...register("organization")}
            />
            {errors.organization && (
              <p className="text-[11px] text-red-muted">
                {errors.organization.message}
              </p>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="app-loc">Location (City, State) *</Label>
              <Input
                id="app-loc"
                placeholder="e.g., Anand, Gujarat"
                {...register("location")}
              />
              {errors.location && (
                <p className="text-[11px] text-red-muted">{errors.location.message}</p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="app-purpose">Care Purpose *</Label>
              <select
                id="app-purpose"
                {...register("intendedPurpose")}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 text-xs"
              >
                <option value="Gaushala / Sanctuary Care">
                  Gaushala / Sanctuary Care
                </option>
                <option value="Natural Breeding / Draft Work">
                  Natural Breeding / Draft Work
                </option>
                <option value="Smallholder Companion & Draft">
                  Smallholder Companion & Draft
                </option>
                <option value="Educational / Research Farm">
                  Educational / Research Farm
                </option>
              </select>
            </div>
          </div>

          <label className="flex items-start gap-2.5 rounded-lg border border-border bg-[#FAFAF6] p-3 text-xs text-charcoal cursor-pointer">
            <input
              type="checkbox"
              {...register("pledgeConfirmed")}
              className="mt-0.5 h-4 w-4 accent-forest"
            />
            <span className="leading-relaxed">
              I confirm this adoption is strictly for ethical, non-commercial care and agree to cooperative shelter verification and post-adoption follow-ups.
            </span>
          </label>
          {errors.pledgeConfirmed && (
            <p className="text-[11px] text-red-muted">
              {errors.pledgeConfirmed.message}
            </p>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit">Submit Application</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
