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
  switch (status) {
    case "Verified":
      return (
        <Badge variant="success">
          <CheckCircle2 className="h-3 w-3" />
          Verified
        </Badge>
      );
    case "Pending Review":
      return (
        <Badge variant="warning">
          <Clock className="h-3 w-3" />
          Pending Review
        </Badge>
      );
    case "Unverified":
      return (
        <Badge variant="neutral">
          <AlertTriangle className="h-3 w-3" />
          Unverified
        </Badge>
      );
    case "Not Verified":
      return (
        <Badge variant="neutral">
          <HelpCircle className="h-3 w-3" />
          Not Verified
        </Badge>
      );
    case "Not Recorded":
    default:
      return (
        <Badge variant="outline" className="text-muted-foreground border-dashed">
          <HelpCircle className="h-3 w-3" />
          Not Recorded
        </Badge>
      );
  }
}

export function EvidenceSourceBadge({ source }: { source: EvidenceSource }) {
  switch (source) {
    case "Verified":
      return (
        <Badge variant="success">
          <CheckCircle2 className="h-3 w-3" />
          Verified
        </Badge>
      );
    case "Camera observed":
      return (
        <Badge variant="info">
          <Eye className="h-3 w-3" />
          Camera observed
        </Badge>
      );
    case "Simulated":
      return (
        <Badge variant="warning" className="border-dashed">
          <Cpu className="h-3 w-3" />
          Simulated
        </Badge>
      );
    case "Manually recorded":
    default:
      return (
        <Badge variant="neutral">
          <FileEdit className="h-3 w-3" />
          Manually recorded
        </Badge>
      );
  }
}

export function WelfareTierBadge({ tier }: { tier: WelfareTier }) {
  switch (tier) {
    case "Tier 1 — Exemplary":
      return <Badge variant="success">{tier}</Badge>;
    case "Tier 2 — Assured":
      return <Badge variant="info">{tier}</Badge>;
    case "Tier 3 — Developing":
      return <Badge variant="warning">{tier}</Badge>;
    case "Provisional":
      return <Badge variant="neutral">Provisional</Badge>;
    case "Not Verified":
    default:
      return (
        <Badge variant="outline" className="border-dashed text-muted-foreground">
          Not Verified
        </Badge>
      );
  }
}

export function SeverityBadge({ severity }: { severity: AlertSeverity }) {
  switch (severity) {
    case "Critical":
      return (
        <Badge variant="danger">
          <ShieldAlert className="h-3 w-3" />
          Critical
        </Badge>
      );
    case "Warning":
      return (
        <Badge variant="warning">
          <AlertTriangle className="h-3 w-3" />
          Warning
        </Badge>
      );
    case "Info":
    default:
      return <Badge variant="info">Info</Badge>;
  }
}

export function AlertStatusBadge({ status }: { status: AlertStatus }) {
  switch (status) {
    case "Open":
      return <Badge variant="danger">Open</Badge>;
    case "Assigned":
      return <Badge variant="warning">Assigned</Badge>;
    case "Reviewed":
      return <Badge variant="info">Reviewed</Badge>;
    case "Resolved":
      return <Badge variant="success">Resolved</Badge>;
  }
}

export function AdoptionStatusBadge({ status }: { status: AdoptionStatus }) {
  switch (status) {
    case "Available":
      return <Badge variant="success">Available</Badge>;
    case "Application received":
      return <Badge variant="info">Application received</Badge>;
    case "Under review":
      return <Badge variant="warning">Under review</Badge>;
    case "Approved":
      return <Badge variant="success">Approved</Badge>;
    case "Adopted":
      return <Badge variant="neutral">Adopted</Badge>;
  }
}

export function RecoveryStatusBadge({ status }: { status: RecoveryCaseStatus }) {
  switch (status) {
    case "Open — Active Care":
      return <Badge variant="warning">Open — Active Care</Badge>;
    case "Monitoring Progress":
      return <Badge variant="info">Monitoring Progress</Badge>;
    case "Follow-up Scheduled":
      return <Badge variant="danger">Follow-up Scheduled</Badge>;
    case "Resolved — Vet Cleared":
      return <Badge variant="success">Resolved — Vet Cleared</Badge>;
  }
}
