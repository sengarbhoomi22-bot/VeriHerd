// ============================================================================
// VeriHerd – ReproCare 360 Domain Types
// Structured to align with future FastAPI Pydantic DTOs under /api/v1.
// ============================================================================

export type VerificationStatus =
  | "Verified"
  | "Unverified"
  | "Pending Review"
  | "Not Recorded"
  | "Not Verified";

export type EvidenceSource =
  | "Simulated"
  | "Manually recorded"
  | "Camera observed"
  | "Verified";

export type Species = "Cow" | "Buffalo";

export type WelfareTier =
  | "Tier 1 — Exemplary"
  | "Tier 2 — Assured"
  | "Tier 3 — Developing"
  | "Provisional"
  | "Not Verified";

export type ReproductiveStatus =
  | "Pregnant"
  | "Inseminated (Awaiting Check)"
  | "Open / Cycling"
  | "Post-Calving"
  | "Under Recovery"
  | "Dry Period"
  | "Not Recorded";

export type AnimalLifecycleStatus = "Active" | "Under Care" | "Retired";

export interface Cooperative {
  id: string;
  name: string;
  district: string;
  state: string;
  code: string;
  memberFarmsCount: number;
}

export interface Farm {
  id: string;
  code: string;
  name: string;
  cooperativeId: string;
  village: string;
  district: string;
  state: string;
  farmerName: string;
  farmerPhone: string;
  shedType: "Loose Housing" | "Semi-Open Stanchion" | "Tie-Stall (Transitioning)" | "Open Paddock";
  registeredAnimalsCount: number;
  provisionalWelfareScore: number;
  welfareTier: WelfareTier;
  dataCoveragePercent: number;
  confidenceLevel: "High" | "Moderate" | "Low";
  lastInspectionDate: string | null;
  verificationStatus: VerificationStatus;
  hasSmartShedCamera: boolean;
}

export interface Animal {
  id: string; // e.g., "VH-ANM-1001"
  earTagId: string; // Bharat Pashudhan / INAPH-style 12-digit tag
  name: string;
  species: Species;
  breed: string;
  sex: "Female" | "Male";
  dateOfBirth: string;
  ageMonths: number;
  farmId: string;
  reproductiveStatus: ReproductiveStatus;
  lactationNumber: number | null;
  welfareTier: WelfareTier;
  lastVetCheck: string | null;
  lastVetName: string | null;
  verificationStatus: VerificationStatus;
  bodyConditionNote: string | null;
  lifecycleStatus: AnimalLifecycleStatus;
  coatColor: string;
  weightKg: number | null;
  housingPen: string;
}

export type ReproductiveEventType =
  | "Artificial Insemination"
  | "Pregnancy Confirmation"
  | "Calving"
  | "Complication"
  | "Recovery Case"
  | "Veterinary Follow-up";

export interface ReproductiveEvent {
  id: string;
  animalId: string;
  farmId: string;
  eventType: ReproductiveEventType;
  eventDate: string;
  recordedAt: string;
  recordedBy: string;
  evidenceSource: EvidenceSource;
  verificationStatus: VerificationStatus;
  title: string;
  notes: string;
  // Event-specific optional metadata
  sireOrBullCode?: string;
  aiTechnician?: string;
  pregnancyResult?: "Confirmed Pregnant" | "Open / Negative" | "Inconclusive";
  estimatedDueDate?: string;
  calvingOutcome?: "Normal Unassisted" | "Assisted" | "Twin Birth" | "Stillbirth";
  calfSex?: "Female" | "Male";
  calfTagId?: string;
  complicationCategory?:
    | "Retained Placenta"
    | "Dystocia Follow-up"
    | "Delayed Involution"
    | "Post-Partum Fever Observation"
    | "Calving Injury Observation"
    | "Other Clinical Observation";
  severity?: "Low" | "Moderate" | "High";
  veterinarianName?: string;
  followUpDueDate?: string;
  recoveryCaseId?: string;
}

export type RecoveryCaseStatus =
  | "Open — Active Care"
  | "Monitoring Progress"
  | "Follow-up Scheduled"
  | "Resolved — Vet Cleared";

export interface RecoveryCase {
  id: string;
  animalId: string;
  farmId: string;
  linkedEventId: string;
  caseTitle: string;
  category: string;
  openedDate: string;
  lastUpdated: string;
  status: RecoveryCaseStatus;
  severity: "Low" | "Moderate" | "High";
  assignedVet: string;
  nextFollowUpDate: string | null;
  verificationStatus: VerificationStatus;
  evidenceSource: EvidenceSource;
  careProtocolNote: string;
  withdrawalPeriodEnd?: string | null;
  responseTimeHours: number; // How promptly farm reported/acted (ethical scoring input)
  progressNotes: Array<{
    id: string;
    date: string;
    author: string;
    note: string;
    verified: boolean;
  }>;
}

export interface VetFollowUp {
  id: string;
  animalId: string;
  farmId: string;
  recoveryCaseId?: string;
  reason: string;
  scheduledDate: string;
  assignedVet: string;
  status: "Upcoming" | "Overdue" | "Completed" | "Rescheduled";
  priority: "Routine" | "Important" | "Urgent";
  verificationStatus: VerificationStatus;
}

export interface ShedCamera {
  id: string;
  farmId: string;
  name: string;
  location: string;
  status: "Simulated Feed" | "Offline (Not Connected)" | "Planned Integration";
  resolution: string;
  fpsPlaceholder: string;
  monitoredAnimalIds: string[];
  lastSampleTimestamp: string;
  tetheringVisible: boolean;
  pipelineVersion: string;
}

export interface BehaviorObservation {
  id: string;
  cameraId: string;
  farmId: string;
  animalId: string | null;
  windowStart: string;
  windowEnd: string;
  feedingMinutes: number;
  drinkingEvents: number;
  lyingMinutes: number;
  standingMinutes: number;
  tetheringObserved: "Loose / Untethered" | "Temporary Tether (<4h)" | "Prolonged Tether Observed" | "Not Visible";
  evidenceSource: EvidenceSource;
  qualityScore: number; // 0.0 - 1.0 pipeline coverage indicator (Phase 2 contract)
  notes: string;
}

export type WelfarePrincipleKey =
  | "reproductive_health"
  | "calf_care"
  | "feeding"
  | "housing_comfort";

export interface WelfareIndicator {
  id: string;
  principle: WelfarePrincipleKey;
  code: string;
  name: string;
  description: string;
  provisionalScore: number | null; // null = missing data ("Not Recorded")
  maxScore: number;
  status: "Strong" | "Adequate" | "Needs Attention" | "Not Recorded" | "Not Verified";
  verificationStatus: VerificationStatus;
  evidenceSource: EvidenceSource;
  rationale: string;
  lastUpdated: string | null;
  linkedRecordCount: number;
}

export interface WelfareAssessment {
  farmId: string;
  assessmentPeriod: string;
  overallProvisionalScore: number;
  welfareTier: WelfareTier;
  dataCoveragePercent: number;
  confidenceLevel: "High" | "Moderate" | "Low";
  confidenceRationale: string;
  principleScores: Record<WelfarePrincipleKey, number | null>;
  missingInformation: string[];
  indicators: WelfareIndicator[];
  monthlyTrend: Array<{
    month: string;
    reproductive: number;
    calfCare: number;
    feeding: number;
    housing: number;
    overall: number;
    coverage: number;
  }>;
}

export type AlertCategory =
  | "Overdue Vet Follow-up"
  | "Upcoming Follow-up"
  | "Recovery Monitoring"
  | "Behaviour Anomaly"
  | "Environmental Alert";

export type AlertSeverity = "Critical" | "Warning" | "Info";

export type AlertStatus = "Open" | "Reviewed" | "Assigned" | "Resolved";

export interface WelfareAlert {
  id: string;
  title: string;
  description: string;
  category: AlertCategory;
  severity: AlertSeverity;
  status: AlertStatus;
  farmId: string;
  animalId: string | null;
  linkedFollowUpId?: string;
  linkedRecoveryCaseId?: string;
  createdAt: string;
  assignedVet: string | null;
  evidenceSource: EvidenceSource;
  verificationStatus: VerificationStatus;
  resolutionNote?: string;
}

export type AdoptionStatus =
  | "Available"
  | "Application received"
  | "Under review"
  | "Approved"
  | "Adopted";

export interface MaleCalf {
  id: string;
  earTagId: string;
  name: string;
  species: Species;
  breed: string;
  damAnimalId: string | null;
  farmId: string;
  dateOfBirth: string;
  ageMonths: number;
  weightKg: number | null;
  colostrumFedRecorded: boolean;
  vaccinationStatus: "Up to date" | "Partial — In Progress" | "Not Recorded";
  healthRecordStatus: VerificationStatus;
  adoptionStatus: AdoptionStatus;
  careSummary: string;
  dehorningOrCareNote: string;
  temperament: string;
}

export interface AdoptionApplication {
  id: string;
  calfId: string;
  applicantName: string;
  organization: string;
  location: string;
  phone: string;
  intendedPurpose:
    | "Natural Breeding / Draft Work"
    | "Gaushala / Sanctuary Care"
    | "Smallholder Companion & Draft"
    | "Educational / Research Farm";
  shelterVerified: boolean;
  status: AdoptionStatus;
  submittedDate: string;
  reviewerNote: string;
}

export interface MilkBatch {
  id: string; // e.g., "VH-MLK-2026-1223-A"
  batchCode: string;
  collectionDate: string;
  shift: "Morning" | "Evening";
  cooperativeId: string;
  chillingCenter: string;
  totalVolumeLitres: number;
  participatingFarmIds: string[];
  verificationStatus: VerificationStatus;
  verifiedEvidencePercent: number;
  animalCoveragePercent: number;
  qrPayloadUrl: string;
  notes: string;
  qualityCheckStatus: "Passed — Lab Verified" | "Pending Lab Check" | "Not Recorded";
  incentiveBand: "Bonus Band A" | "Standard Band B" | "Provisional";
}

export interface ActivityItem {
  id: string;
  timestamp: string;
  title: string;
  detail: string;
  farmId: string;
  animalId?: string;
  category: "reproductive" | "recovery" | "welfare" | "alert" | "calfcare" | "traceability" | "shed";
  evidenceSource: EvidenceSource;
}

export interface Veterinarian {
  id: string;
  name: string;
  registrationNumber: string;
  specialization: string;
  zone: string;
  phone: string;
}
