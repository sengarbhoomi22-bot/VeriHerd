"use client";

import * as React from "react";
import {
  CheckCircle2,
  Clock,
  AlertTriangle,
  HelpCircle,
  Eye,
  FileEdit,
  Cpu,
  ShieldAlert,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useTranslations } from "@/i18n";
import type {
  VerificationStatus,
  EvidenceSource,
  WelfareTier,
  AlertSeverity,
  AlertStatus,
  AdoptionStatus,
  RecoveryCaseStatus,
} from "@/types";

export function VerificationBadge({ status }: { status: VerificationStatus }) {
  const t = useTranslations();
  switch (status) {
    case "Verified":
      return (
        <Badge variant="success">
          <CheckCircle2 className="h-3 w-3" />
          {t.badges.verified}
        </Badge>
      );
    case "Pending Review":
      return (
        <Badge variant="warning">
          <Clock className="h-3 w-3" />
          {t.badges.pendingReview}
        </Badge>
      );
    case "Unverified":
      return (
        <Badge variant="neutral">
          <AlertTriangle className="h-3 w-3" />
          {t.badges.unverified}
        </Badge>
      );
    case "Not Verified":
      return (
        <Badge variant="neutral">
          <HelpCircle className="h-3 w-3" />
          {t.badges.notVerified}
        </Badge>
      );
    case "Not Recorded":
    default:
      return (
        <Badge variant="outline" className="text-muted-foreground border-dashed">
          <HelpCircle className="h-3 w-3" />
          {t.badges.notRecorded}
        </Badge>
      );
  }
}

export function EvidenceSourceBadge({ source }: { source: EvidenceSource }) {
  const t = useTranslations();
  switch (source) {
    case "Verified":
      return (
        <Badge variant="success">
          <CheckCircle2 className="h-3 w-3" />
          {t.badges.verified}
        </Badge>
      );
    case "Camera observed":
      return (
        <Badge variant="info">
          <Eye className="h-3 w-3" />
          {t.badges.cameraObserved}
        </Badge>
      );
    case "Simulated":
      return (
        <Badge variant="warning" className="border-dashed">
          <Cpu className="h-3 w-3" />
          {t.badges.simulated}
        </Badge>
      );
    case "Manually recorded":
    default:
      return (
        <Badge variant="neutral">
          <FileEdit className="h-3 w-3" />
          {t.badges.manuallyRecorded}
        </Badge>
      );
  }
}

export function WelfareTierBadge({ tier }: { tier: WelfareTier }) {
  const t = useTranslations();
  switch (tier) {
    case "Tier 1 — Exemplary":
      return <Badge variant="success">{t.badges.tier1Exemplary}</Badge>;
    case "Tier 2 — Assured":
      return <Badge variant="info">{t.badges.tier2Assured}</Badge>;
    case "Tier 3 — Developing":
      return <Badge variant="warning">{t.badges.tier3Developing}</Badge>;
    case "Provisional":
      return <Badge variant="neutral">{t.badges.provisional}</Badge>;
    case "Not Verified":
    default:
      return (
        <Badge variant="outline" className="border-dashed text-muted-foreground">
          {t.badges.notVerified}
        </Badge>
      );
  }
}

export function SeverityBadge({ severity }: { severity: AlertSeverity }) {
  const t = useTranslations();
  switch (severity) {
    case "Critical":
      return (
        <Badge variant="danger">
          <ShieldAlert className="h-3 w-3" />
          {t.badges.critical}
        </Badge>
      );
    case "Warning":
      return (
        <Badge variant="warning">
          <AlertTriangle className="h-3 w-3" />
          {t.badges.warning}
        </Badge>
      );
    case "Info":
    default:
      return <Badge variant="info">{t.badges.info}</Badge>;
  }
}

export function AlertStatusBadge({ status }: { status: AlertStatus }) {
  const t = useTranslations();
  switch (status) {
    case "Open":
      return <Badge variant="danger">{t.badges.open}</Badge>;
    case "Assigned":
      return <Badge variant="warning">{t.badges.assigned}</Badge>;
    case "Reviewed":
      return <Badge variant="info">{t.badges.reviewed}</Badge>;
    case "Resolved":
      return <Badge variant="success">{t.badges.resolved}</Badge>;
  }
}

export function AdoptionStatusBadge({ status }: { status: AdoptionStatus }) {
  const t = useTranslations();
  switch (status) {
    case "Available":
      return <Badge variant="success">{t.badges.available}</Badge>;
    case "Application received":
      return <Badge variant="info">{t.badges.applicationReceived}</Badge>;
    case "Under review":
      return <Badge variant="warning">{t.badges.underReview}</Badge>;
    case "Approved":
      return <Badge variant="success">{t.badges.approved}</Badge>;
    case "Adopted":
      return <Badge variant="neutral">{t.badges.adopted}</Badge>;
  }
}

export function RecoveryStatusBadge({ status }: { status: RecoveryCaseStatus }) {
  const t = useTranslations();
  switch (status) {
    case "Open — Active Care":
      return <Badge variant="warning">{t.badges.openActiveCare}</Badge>;
    case "Monitoring Progress":
      return <Badge variant="info">{t.badges.monitoringProgress}</Badge>;
    case "Follow-up Scheduled":
      return <Badge variant="danger">{t.badges.followupScheduled}</Badge>;
    case "Resolved — Vet Cleared":
      return <Badge variant="success">{t.badges.resolvedVetCleared}</Badge>;
  }
}
