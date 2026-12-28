"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  AlertStatusBadge,
  EvidenceSourceBadge,
  SeverityBadge,
  VerificationBadge,
} from "@/components/shared/status-badge";
import { useVeriHerd } from "@/hooks/use-veriherd-store";
import { useLanguage } from "@/i18n";
import { formatDateTime } from "@/lib/utils";
import { toast } from "sonner";
import type { AlertStatus, WelfareAlert } from "@/types";

interface AlertDetailDialogProps {
  alert: WelfareAlert | null;
  onClose: () => void;
}

export function AlertDetailDialog({ alert, onClose }: AlertDetailDialogProps) {
  const { locale } = useLanguage();
  const { veterinarians, getFarmById, getAnimalById, updateAlert } = useVeriHerd();
  const [status, setStatus] = useState<AlertStatus>("Open");
  const [assignedVet, setAssignedVet] = useState<string>("");
  const [resolutionNote, setResolutionNote] = useState<string>("");

  useEffect(() => {
    if (alert) {
      setStatus(alert.status);
      setAssignedVet(alert.assignedVet ?? "");
      setResolutionNote(alert.resolutionNote ?? "");
    }
  }, [alert]);

  if (!alert) return null;

  const farm = getFarmById(alert.farmId);
  const animal = alert.animalId ? getAnimalById(alert.animalId) : undefined;

  const handleSave = () => {
    updateAlert(alert.id, {
      status,
      assignedVet: assignedVet || null,
      resolutionNote: resolutionNote.trim() || undefined,
    });
    toast.success(`Alert ${alert.id} updated`, {
      description: `Status: ${status}${assignedVet ? ` · Assigned to ${assignedVet}` : ""}`,
    });
    onClose();
  };

  return (
    <Dialog open={Boolean(alert)} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <div className="flex flex-wrap items-center gap-1.5 mb-1">
            <span className="font-mono text-[11px] text-muted-foreground">
              {alert.id}
            </span>
            <SeverityBadge severity={alert.severity} />
            <AlertStatusBadge status={alert.status} />
            <EvidenceSourceBadge source={alert.evidenceSource} />
          </div>
          <DialogTitle>{alert.title}</DialogTitle>
          <DialogDescription>
            {alert.category} · Created {formatDateTime(alert.createdAt, locale)}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 text-xs">
          <div className="rounded-lg border border-border bg-[#FAFAF6] p-3.5 leading-relaxed text-charcoal">
            {alert.description}
          </div>

          <div className="grid grid-cols-2 gap-3 text-[11px]">
            <div>
              <span className="text-muted-foreground block">Farm</span>
              <span className="font-medium text-charcoal">
                {farm?.name ?? alert.farmId}
              </span>
            </div>
            <div>
              <span className="text-muted-foreground block">Animal Reference</span>
              {animal ? (
                <Link
                  href={`/animals/${animal.id}`}
                  onClick={onClose}
                  className="font-semibold text-forest hover:underline"
                >
                  {animal.name} ({animal.id})
                </Link>
              ) : (
                <span className="text-muted-foreground">Farm / Shed-level alert</span>
              )}
            </div>
            <div>
              <span className="text-muted-foreground block">Verification</span>
              <div className="mt-0.5">
                <VerificationBadge status={alert.verificationStatus} />
              </div>
            </div>
            {alert.linkedRecoveryCaseId && (
              <div>
                <span className="text-muted-foreground block">Recovery Case</span>
                <span className="font-mono font-semibold text-forest">
                  {alert.linkedRecoveryCaseId}
                </span>
              </div>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2 border-t border-border pt-3">
            <div className="space-y-1.5">
              <Label htmlFor="al-status">Update Status</Label>
              <select
                id="al-status"
                value={status}
                onChange={(e) => setStatus(e.target.value as AlertStatus)}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 text-xs"
              >
                <option value="Open">Open</option>
                <option value="Reviewed">Reviewed</option>
                <option value="Assigned">Assigned</option>
                <option value="Resolved">Resolved</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="al-vet">Assign Veterinary Professional</Label>
              <select
                id="al-vet"
                value={assignedVet}
                onChange={(e) => {
                  setAssignedVet(e.target.value);
                  if (e.target.value && status === "Open") {
                    setStatus("Assigned");
                  }
                }}
                className="flex h-9 w-full rounded-md border border-input bg-white px-3 text-xs"
              >
                <option value="">Unassigned</option>
                {veterinarians.map((v) => (
                  <option key={v.id} value={v.name}>
                    {v.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="al-note">Review / Resolution Note</Label>
            <Textarea
              id="al-note"
              rows={2}
              value={resolutionNote}
              onChange={(e) => setResolutionNote(e.target.value)}
              placeholder="Document follow-up call, reschedule date, or review outcome…"
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={handleSave}>Save Changes</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
