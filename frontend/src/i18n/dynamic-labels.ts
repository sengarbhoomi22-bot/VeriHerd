/**
 * Centralized presentation-layer formatters for backend enum/category values.
 *
 * All functions translate ONLY the displayed string using the active `t`
 * dictionary and never mutate underlying API/database enum values. Unknown or
 * user-entered values fall back safely to their original representation.
 */

import type { TranslationKeys } from "./types";

export function formatSpeciesLabel(
  species: string | null | undefined,
  t: TranslationKeys
): string {
  if (!species) return "";
  switch (species.trim().toLowerCase()) {
    case "cow":
      return t.reports.speciesCow;
    case "buffalo":
      return t.reports.speciesBuffalo;
    default:
      return species;
  }
}

export function formatSexLabel(
  sex: string | null | undefined,
  t: TranslationKeys
): string {
  if (!sex) return "";
  switch (sex.trim().toLowerCase()) {
    case "female":
      return t.reports.sexFemale;
    case "male":
      return t.reports.sexMale;
    case "unknown":
      return t.reports.sexUnknown;
    default:
      return sex;
  }
}

export function formatBreedLabel(
  breed: string | null | undefined,
  t: TranslationKeys
): string {
  if (!breed) return "";
  switch (breed.trim().toLowerCase()) {
    case "gir":
      return t.breeds.gir;
    case "sahiwal":
      return t.breeds.sahiwal;
    case "red sindhi":
      return t.breeds.redSindhi;
    case "murrah":
      return t.breeds.murrah;
    case "murrah buffalo":
      return t.breeds.murrahBuffalo;
    case "mehsana":
      return t.breeds.mehsana;
    case "mehsana buffalo":
      return t.breeds.mehsanaBuffalo;
    case "jersey":
      return t.breeds.jersey;
    case "jersey crossbred":
      return t.breeds.jerseyCrossbred;
    case "holstein friesian":
      return t.breeds.holsteinFriesian;
    case "holstein friesian crossbred":
      return t.breeds.holsteinFriesianCrossbred;
    default:
      // Preserve custom/unlisted breed names verbatim.
      return breed;
  }
}

export function formatRoleLabel(
  role: string | null | undefined,
  t: TranslationKeys
): string {
  if (!role) return "";
  switch (role.trim().toLowerCase()) {
    case "owner":
      return t.settings.roleOwner;
    case "farmer":
      return t.settings.roleFarmer;
    case "veterinarian":
      return t.settings.roleVeterinarian;
    case "inspector":
      return t.settings.roleInspector;
    case "viewer":
      return t.settings.roleViewer;
    case "standard":
      return t.settings.roleStandard;
    case "platform_admin":
      return t.settings.rolePlatformAdmin;
    case "coop_admin":
      return t.dynamicLabels.coopAdmin;
    case "coop_analyst":
      return t.dynamicLabels.coopAnalyst;
    case "coop_viewer":
      return t.dynamicLabels.coopViewer;
    case "ngo_admin":
      return t.dynamicLabels.ngoAdmin;
    case "ngo_staff":
      return t.dynamicLabels.ngoStaff;
    default:
      return role;
  }
}

export function formatHousingTypeLabel(
  housing: string | null | undefined,
  t: TranslationKeys
): string {
  if (!housing) return "";
  switch (housing.trim().toLowerCase()) {
    case "loose":
      return t.settings.housingLoose;
    case "tied":
      return t.settings.housingTied;
    case "mixed":
      return t.settings.housingMixed;
    case "unknown":
      return t.settings.housingUnknown;
    default:
      return housing;
  }
}

export function formatDynamicStatusLabel(
  value: string | null | undefined,
  t: TranslationKeys
): string {
  if (!value) return "";
  switch (value.trim().toLowerCase()) {
    // Lifecycle & membership statuses
    case "active":
      return t.animals.statusActive;
    case "deceased":
      return t.animals.statusDeceased;
    case "transferred":
      return t.dynamicLabels.transferred;
    case "sold":
      return t.dynamicLabels.sold;
    case "inactive":
      return t.dynamicLabels.inactive;
    case "suspended":
      return t.settings.statusSuspended;
    case "revoked":
      return t.settings.statusRevoked;
    case "expired":
      return t.dynamicLabels.expired;
    case "superseded":
      return t.dynamicLabels.superseded;

    // Verification & workflow statuses
    case "verified":
      return t.dynamicLabels.verified;
    case "not_verified":
      return t.reports.caseStatusNotVerified;
    case "pending_vet_verification":
      return t.dynamicLabels.pendingVetVerification;
    case "flagged":
      return t.dynamicLabels.flagged;
    case "accepted":
      return t.dynamicLabels.accepted;
    case "rejected":
      return t.dynamicLabels.rejected;
    case "pending":
      return t.recovery.statusPending;
    case "processing":
      return t.dynamicLabels.processing;
    case "planned":
      return t.reports.caseStatusPlanned;
    case "completed":
      return t.reports.caseStatusCompleted;
    case "overdue":
      return t.reports.caseStatusOverdue;
    case "dispatched":
      return t.recovery.statusDispatched;
    case "acknowledged":
      return t.recovery.statusAcknowledged;
    case "cancelled":
      return t.recovery.statusCancelled;
    case "failed":
      return t.recovery.statusFailed;
    case "draft":
      return t.dynamicLabels.draft;
    case "published":
      return t.dynamicLabels.published;
    case "pending_approval":
      return t.dynamicLabels.pendingApproval;
    case "calculated":
      return t.dynamicLabels.calculated;
    case "approved":
      return t.badges.approved;
    case "paid":
      return t.dynamicLabels.paid;
    case "registered":
      return t.dynamicLabels.registered;
    case "listed_for_adoption":
      return t.dynamicLabels.listedForAdoption;
    case "claimed":
      return t.dynamicLabels.claimed;
    case "handed_over":
      return t.dynamicLabels.handedOver;
    case "adopted":
      return t.badges.adopted;
    case "escalated":
      return t.dynamicLabels.escalated;
    case "needs_followup":
      return t.dynamicLabels.needsFollowup;
    case "insufficient_evidence":
      return t.dynamicLabels.insufficientEvidence;
    case "confirmed_alive":
      return t.dynamicLabels.confirmedAlive;
    case "concern_flagged":
      return t.dynamicLabels.concernFlagged;

    // Event, check, reminder & declaration types
    case "service_ai":
      return t.dynamicLabels.serviceAi;
    case "pregnancy_check":
      return t.dynamicLabels.pregnancyCheck;
    case "calving":
      return t.dynamicLabels.calving;
    case "complication":
      return t.dynamicLabels.complication;
    case "routine_audit":
      return t.dynamicLabels.routineAudit;
    case "flagged_case_review":
      return t.dynamicLabels.flaggedCaseReview;
    case "drug_spot_check":
      return t.dynamicLabels.drugSpotCheck;
    case "calf_adoption_check":
      return t.dynamicLabels.calfAdoptionCheck;
    case "upcoming_due":
      return t.dynamicLabels.upcomingDue;
    case "due_today":
      return t.dynamicLabels.dueToday;
    case "overdue_followup":
      return t.dynamicLabels.overdueFollowup;
    case "intervention_drug_record":
      return t.recovery.interventionDrugRecord;
    case "zero_oxytocin_pledge":
      return t.recovery.zeroOxytocinPledge;
    case "withdrawal_notice":
      return t.recovery.withdrawalNotice;
    case "other":
      return t.recovery.other;

    // Welfare tiers
    case "gold":
      return t.traceability.batchDetails.tierGold;
    case "silver":
      return t.traceability.batchDetails.tierSilver;
    case "bronze":
      return t.traceability.batchDetails.tierBronze;
    case "needs_support":
      return t.traceability.batchDetails.tierNeedsSupport;

    // Severities
    case "mild":
      return t.dynamicLabels.mild;
    case "moderate":
      return t.dynamicLabels.moderate;
    case "severe":
      return t.dynamicLabels.severe;
    case "unknown":
      return t.reports.sexUnknown;

    default:
      return value.replace(/_/g, " ");
  }
}

export function formatWelfarePrincipleLabel(
  principle: string | null | undefined,
  t: TranslationKeys
): string {
  if (!principle) return "";
  switch (principle.trim().toLowerCase()) {
    case "reproductive_health":
      return t.welfare.principleReproductiveHealth;
    case "calf_care":
      return t.nav.calfCare;
    case "feeding":
      return t.welfare.principleFeeding;
    case "housing":
      return t.welfare.principleHousing;
    case "housing_comfort":
      return t.welfare.principleHousingComfort;
    default:
      return principle.replace(/_/g, " ");
  }
}

export function formatBehaviorLabel(
  behavior: string | null | undefined,
  t: TranslationKeys
): string {
  if (!behavior) return "";
  switch (behavior.trim().toUpperCase()) {
    case "STANDING":
      return t.smartShed.behaviorStanding;
    case "LYING":
      return t.smartShed.behaviorLying;
    case "WALKING":
      return t.smartShed.behaviorWalking;
    case "INACTIVE":
      return t.smartShed.behaviorInactive;
    case "UNKNOWN":
      return t.smartShed.behaviorUnknown;
    case "FEEDING":
      return t.smartShed.behaviorFeeding;
    case "DRINKING":
      return t.smartShed.behaviorDrinking;
    default: {
      const normalized = behavior.trim().replace(/_/g, " ").toLowerCase();
      return normalized.charAt(0).toUpperCase() + normalized.slice(1);
    }
  }
}
