// ============================================================================
// Vatasara Authoritative Backend API TypeScript Contracts
// Generated directly from FastAPI OpenAPI components (143 schemas/enums).
// Do not invent fields that do not exist in backend/app/schemas/.
// ============================================================================

export interface AiSummaryCreate {
  question_text: string;
}

export interface AiSummaryListResponse {
  items: Array<AiSummaryResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface AiSummaryResponse {
  id: string;
  animal_id: string;
  farm_id: string;
  requested_by_user_id: string;
  question_text: string;
  summary_text: string;
  retrieval_method: string;
  retrieval_scope: Record<string, unknown>;
  source_event_ids: Array<string>;
  is_insufficient_evidence: boolean;
  model_name: string | null;
  disclaimer_label: string;
  status: "completed" | "insufficient_evidence" | "rejected_ungrounded" | "failed";
  created_at: string;
}

export interface AnimalBehaviorTimeline {
  job_id: string;
  video_id: string;
  farm_id?: string | null;
  track_id: number;
  first_seen_seconds: number;
  last_seen_seconds: number;
  total_observed_duration_seconds: number;
  duration_by_behavior_seconds: Record<string, number>;
  average_confidence_by_behavior: Record<string, number | null>;
  transition_count: number;
  observation_count: number;
  classification_methods_used?: Array<"heuristic" | "model">;
  segments?: Array<BehaviorSegment>;
  transitions?: Array<BehaviorTransition>;
  note?: string;
}

export interface AnimalCreate {
  pashu_aadhaar_tag?: string | null;
  display_name?: string | null;
  species: "cow" | "buffalo";
  breed?: string | null;
  sex: "female" | "male" | "unknown";
  dob?: string | null;
  dob_is_estimated?: boolean;
  mother_animal_id?: string | null;
}

export interface AnimalDeathReportRequest {
  version: number;
  deceased_at: string;
  note?: string | null;
}

export interface AnimalDeathVerificationRequest {
  version: number;
  death_verification_status: "verified" | "flagged";
  death_verification_note?: string | null;
}

export interface AnimalDetection {
  class_id: number;
  class_name: string;
  confidence: number;
  bbox: BoundingBox;
  frame_number: number;
  timestamp_seconds: number;
  track_id?: number | null;
  display_label: string;
}

export interface AnimalListResponse {
  items: Array<AnimalResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface AnimalResponse {
  id: string;
  current_farm_id: string;
  pashu_aadhaar_tag: string | null;
  display_name: string | null;
  species: "cow" | "buffalo";
  breed: string | null;
  sex: "female" | "male" | "unknown";
  dob: string | null;
  dob_is_estimated: boolean;
  mother_animal_id: string | null;
  status: "active" | "transferred" | "sold" | "deceased" | "inactive";
  deceased_at: string | null;
  death_reported_by_user_id: string | null;
  death_verification_status: "not_applicable" | "pending_vet_verification" | "verified" | "flagged";
  death_verified_by_vet_id: string | null;
  death_verified_at: string | null;
  death_verification_note: string | null;
  created_by_user_id: string;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface AnimalTimelineResponse {
  animal: AnimalResponse;
  entries: Array<TimelineEntry>;
  visibility_note: string;
}

export interface AnimalTransferActionRequest {
  notes?: string | null;
}

export interface AnimalTransferCreate {
  to_farm_id: string;
  notes?: string | null;
}

export interface AnimalTransferListResponse {
  items: Array<AnimalTransferResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface AnimalTransferResponse {
  id: string;
  animal_id: string;
  from_farm_id: string;
  to_farm_id: string;
  status: "pending" | "completed" | "cancelled" | "rejected";
  initiated_by_user_id: string;
  approved_by_user_id: string | null;
  transferred_at: string | null;
  notes: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface AnimalUpdate {
  version: number;
  pashu_aadhaar_tag?: string | null;
  display_name?: string | null;
  breed?: string | null;
  sex?: "female" | "male" | "unknown" | null;
  dob?: string | null;
  dob_is_estimated?: boolean | null;
  mother_animal_id?: string | null;
  status?: "active" | "sold" | "inactive" | null;
}

export interface AnimalWelfareAssessment {
  job_id: string;
  video_id: string;
  track_id: number;
  assessed_at: string;
  status: "INSUFFICIENT_EVIDENCE" | "OBSERVATIONS_AVAILABLE" | "ATTENTION_REQUIRED";
  scoring_enabled?: boolean;
  provisional_score?: number | null;
  scoring_note: string;
  window: ObservationWindow;
  total_observed_duration_seconds: number;
  known_behavior_percent: number;
  behavior_breakdown: Record<string, BehaviorAggregate>;
  evidence: WelfareEvidenceEvaluation;
  indicators: Array<WelfareIndicatorResult>;
  potential_concerns?: Array<string>;
  insufficiency_reasons?: Array<string>;
  explanation: string;
  recommended_action: string;
  limitations?: Array<string>;
  identity_note?: string;
}

export interface BatchFarmShareInput {
  farm_id: string;
  welfare_tier_id?: string | null;
  tier_at_collection: "gold" | "silver" | "bronze" | "needs_support" | "not_verified";
  share_value: number | string;
  share_unit: "litres" | "kg" | "percent";
}

export interface BatchFarmShareResponse {
  id: string;
  batch_id: string;
  cooperative_id: string;
  farm_id: string;
  welfare_tier_id: string | null;
  tier_at_collection: "gold" | "silver" | "bronze" | "needs_support" | "not_verified";
  share_value: string;
  share_unit: "litres" | "kg" | "percent";
  created_at: string;
}

export interface BehaviorAggregate {
  behavior: "STANDING" | "LYING" | "WALKING" | "FEEDING" | "DRINKING" | "INACTIVE" | "UNKNOWN";
  duration_seconds: number;
  percent_of_observed_time: number;
  observation_count: number;
  reliable_observation_count: number;
  alert_reliable_observation_count?: number;
  average_confidence?: number | null;
  longest_bout_seconds: number;
  bout_count: number;
}

export interface BehaviorObservation {
  track_id: number;
  frame_number: number;
  timestamp_seconds: number;
  behavior: "STANDING" | "LYING" | "WALKING" | "FEEDING" | "DRINKING" | "INACTIVE" | "UNKNOWN";
  raw_behavior: "STANDING" | "LYING" | "WALKING" | "FEEDING" | "DRINKING" | "INACTIVE" | "UNKNOWN";
  confidence: number;
  raw_confidence?: number | null;
  evidence_quality: "insufficient" | "low" | "moderate" | "high";
  raw_evidence_quality?: "insufficient" | "low" | "moderate" | "high" | null;
  smoothed_held?: boolean;
  classification_method: "heuristic" | "model";
  evidence_source: string;
  supporting_features?: Record<string, number | string | boolean | null>;
  notes?: string | null;
}

export interface BehaviorSegment {
  track_id: number;
  behavior: "STANDING" | "LYING" | "WALKING" | "FEEDING" | "DRINKING" | "INACTIVE" | "UNKNOWN";
  start_time_seconds: number;
  end_time_seconds: number;
  duration_seconds: number;
  observation_count: number;
  average_confidence: number;
  evidence_quality: "insufficient" | "low" | "moderate" | "high";
  classification_method: "heuristic" | "model";
}

export interface BehaviorTransition {
  track_id: number;
  from_behavior: "STANDING" | "LYING" | "WALKING" | "FEEDING" | "DRINKING" | "INACTIVE" | "UNKNOWN";
  to_behavior: "STANDING" | "LYING" | "WALKING" | "FEEDING" | "DRINKING" | "INACTIVE" | "UNKNOWN";
  timestamp_seconds: number;
  frame_number: number;
}

export interface BonusLineInput {
  farm_id: string;
  welfare_tier_id?: string | null;
  litres: number | string;
  verification_state?: "verified" | "not_verified" | "ineligible" | "adjusted";
}

export interface BonusRunApproveRequest {
  notes?: string | null;
}

export interface BonusRunCalculateRequest {
  lines: Array<BonusLineInput>;
}

export interface BonusRunCreate {
  period_start: string;
  period_end: string;
  rule_version_id?: string | null;
  bonus_rule_config?: Record<string, unknown>;
  run_number: number;
  currency?: string;
  notes?: string | null;
}

export interface BonusRunDetailResponse {
  run: BonusRunResponse;
  lines: Array<FarmBonusLineResponse>;
}

export interface BonusRunListResponse {
  items: Array<BonusRunResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface BonusRunResponse {
  id: string;
  cooperative_id: string;
  period_start: string;
  period_end: string;
  rule_version_id: string | null;
  bonus_rule_config: Record<string, unknown>;
  run_number: number;
  status: "draft" | "calculated" | "pending_approval" | "approved" | "rejected" | "paid";
  currency: string;
  total_amount: string;
  calculated_by_user_id: string;
  calculated_at: string;
  approved_by_user_id: string | null;
  approved_at: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface BoundingBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface CalfAdoptionClaimRequest {
  ngo_organization_id: string;
  version: number;
  transport_notes?: string | null;
}

export interface CalfAdoptionCreate {
  transport_notes?: string | null;
}

export interface CalfAdoptionHandoverRequest {
  version: number;
  handover_at?: string | null;
  transport_notes?: string | null;
  handover_file_id?: string | null;
}

export interface CalfAdoptionListResponse {
  items: Array<CalfAdoptionResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface CalfAdoptionResponse {
  id: string;
  calf_id: string;
  farm_id: string;
  listing_status: "listed" | "claimed" | "handover_completed" | "survival_confirmed" | "withdrawn" | "cancelled";
  claiming_ngo_id: string | null;
  claiming_ngo_user_id: string | null;
  listed_at: string;
  claimed_at: string | null;
  handover_at: string | null;
  transport_notes: string | null;
  handover_file_id: string | null;
  survival_check_status: "pending" | "confirmed_alive" | "not_verified" | "concern_flagged";
  survival_checked_at: string | null;
  survival_check_file_id: string | null;
  survival_notes: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface CalfAdoptionSurvivalCheckRequest {
  version: number;
  survival_check_status: "confirmed_alive" | "not_verified" | "concern_flagged";
  survival_checked_at?: string | null;
  survival_notes?: string | null;
  survival_check_file_id?: string | null;
}

export interface CalfCreate {
  mother_animal_id: string;
  calving_event_id?: string | null;
  calf_animal_id?: string | null;
  sex: "male" | "female" | "unknown";
  born_at: string;
}

export interface CalfListResponse {
  items: Array<CalfResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface CalfResponse {
  id: string;
  farm_id: string;
  mother_animal_id: string;
  calving_event_id: string | null;
  calf_animal_id: string | null;
  sex: "male" | "female" | "unknown";
  born_at: string;
  registration_status: "registered" | "listed_for_adoption" | "adopted" | "retained" | "deceased" | "not_verified";
  created_by_user_id: string;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface ComplicationCategoryCreate {
  code: string;
  label: string;
  group_name: string;
  description?: string | null;
}

export interface ComplicationCategoryListResponse {
  items: Array<ComplicationCategoryResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface ComplicationCategoryResponse {
  id: string;
  code: string;
  label: string;
  group_name: string;
  description: string | null;
  is_vet_approved: boolean;
  approved_by_user_id: string | null;
  approved_at: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ComplicationCategoryUpdate {
  label?: string | null;
  group_name?: string | null;
  description?: string | null;
  is_active?: boolean | null;
}

export interface ComplicationCreate {
  category_id: string;
  severity?: "mild" | "moderate" | "severe" | "unknown";
  description?: string | null;
}

export interface ComplicationListResponse {
  items: Array<ComplicationResponse>;
}

export interface ComplicationResponse {
  id: string;
  reproductive_event_id: string;
  farm_id: string;
  category_id: string;
  severity: "mild" | "moderate" | "severe" | "unknown";
  description: string | null;
  vet_approved_category: boolean;
  verified_by_vet_id: string | null;
  verified_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ComplicationVerificationRequest {
  vet_approved_category: boolean;
}

export interface CooperativeCreate {
  name: string;
  code: string;
  region?: string | null;
}

export interface CooperativeListResponse {
  items: Array<CooperativeResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface CooperativeMembershipCreate {
  user_id: string;
  membership_role: "coop_admin" | "coop_analyst" | "coop_viewer";
  status?: "active" | "suspended" | "revoked";
}

export interface CooperativeMembershipListResponse {
  items: Array<CooperativeMembershipResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface CooperativeMembershipResponse {
  id: string;
  user_id: string;
  cooperative_id: string;
  membership_role: "coop_admin" | "coop_analyst" | "coop_viewer";
  status: "active" | "suspended" | "revoked";
  granted_by_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface CooperativeMembershipSummary {
  membership_id: string;
  cooperative_id: string;
  cooperative_name: string;
  cooperative_code: string;
  membership_role: "coop_admin" | "coop_analyst" | "coop_viewer";
  status: "active";
}

export interface CooperativeMembershipUpdate {
  membership_role?: "coop_admin" | "coop_analyst" | "coop_viewer" | null;
  status?: "active" | "suspended" | "revoked" | null;
}

export interface CooperativeResponse {
  id: string;
  name: string;
  code: string;
  region: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface CooperativeUpdate {
  name?: string | null;
  region?: string | null;
  is_active?: boolean | null;
}

export interface CurrentUserResponse {
  id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  platform_role: "standard" | "platform_admin";
  language_pref: "en" | "hi" | "mr";
  practitioner_license_no: string | null;
  is_active: boolean;
  is_demo?: boolean;
  created_at: string;
  farm_memberships: Array<FarmMembershipSummary>;
  cooperative_memberships: Array<CooperativeMembershipSummary>;
}

export interface DrugDeclarationCreate {
  declaration_type: "intervention_drug_record" | "zero_oxytocin_pledge" | "withdrawal_notice" | "other";
  intervention_id?: string | null;
  drug_name?: string | null;
  dose_text?: string | null;
  route_text?: string | null;
  withdrawal_days?: number | null;
  statement_text?: string | null;
  declared_at?: string | null;
}

export interface DrugDeclarationListResponse {
  items: Array<DrugDeclarationResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface DrugDeclarationResponse {
  id: string;
  farm_id: string;
  intervention_id: string | null;
  declaration_type: "intervention_drug_record" | "zero_oxytocin_pledge" | "withdrawal_notice" | "other";
  drug_name: string | null;
  dose_text: string | null;
  route_text: string | null;
  withdrawal_days: number | null;
  statement_text: string | null;
  declared_by_user_id: string;
  declared_at: string;
  verification_status: "not_verified" | "verified" | "flagged";
  verified_by_user_id: string | null;
  verified_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DrugDeclarationVerificationRequest {
  verification_status: "verified" | "flagged";
}

export interface FarmBonusLineResponse {
  id: string;
  bonus_run_id: string;
  cooperative_id: string;
  farm_id: string;
  welfare_tier_id: string | null;
  litres: string;
  eligible_tier: "gold" | "silver" | "bronze" | "needs_support" | "not_verified";
  rate_per_litre: string;
  amount: string;
  verification_state: "verified" | "not_verified" | "ineligible" | "adjusted";
  calculation_snapshot: Record<string, unknown>;
  created_at: string;
}

export interface FarmCreate {
  name: string;
  cooperative_id?: string | null;
  region?: string | null;
  address_text?: string | null;
  housing_type?: "tied" | "loose" | "mixed" | "unknown";
}

export interface FarmListResponse {
  items: Array<FarmResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface FarmMembershipCreate {
  user_id: string;
  membership_role: "owner" | "farmer" | "veterinarian" | "inspector" | "viewer";
  status?: "active" | "invited" | "suspended" | "revoked";
}

export interface FarmMembershipListResponse {
  items: Array<FarmMembershipResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface FarmMembershipResponse {
  id: string;
  user_id: string;
  farm_id: string;
  membership_role: "owner" | "farmer" | "veterinarian" | "inspector" | "viewer";
  status: "active" | "invited" | "suspended" | "revoked";
  granted_by_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface FarmMembershipSummary {
  membership_id: string;
  farm_id: string;
  farm_name: string;
  membership_role: "owner" | "farmer" | "veterinarian" | "inspector" | "viewer";
  status: "active";
}

export interface FarmMembershipUpdate {
  membership_role?: "owner" | "farmer" | "veterinarian" | "inspector" | "viewer" | null;
  status?: "active" | "invited" | "suspended" | "revoked" | null;
}

export interface FarmResponse {
  id: string;
  cooperative_id: string | null;
  name: string;
  region: string | null;
  address_text: string | null;
  housing_type: "tied" | "loose" | "mixed" | "unknown";
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface FarmUpdate {
  name?: string | null;
  cooperative_id?: string | null;
  region?: string | null;
  address_text?: string | null;
  housing_type?: "tied" | "loose" | "mixed" | "unknown" | null;
  is_active?: boolean | null;
}

export interface FieldCheckCreate {
  check_type: "routine_audit" | "flagged_case_review" | "drug_spot_check" | "calf_adoption_check";
  linked_case_id?: string | null;
  linked_animal_id?: string | null;
  linked_declaration_id?: string | null;
  checked_at: string;
  findings: string;
  outcome_status: "verified" | "needs_followup" | "not_verified" | "escalated";
  evidence_file_id?: string | null;
}

export interface FieldCheckListResponse {
  items: Array<FieldCheckResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface FieldCheckResponse {
  id: string;
  farm_id: string;
  inspector_user_id: string;
  check_type: "routine_audit" | "flagged_case_review" | "drug_spot_check" | "calf_adoption_check";
  linked_case_id: string | null;
  linked_animal_id: string | null;
  linked_declaration_id: string | null;
  checked_at: string;
  findings: string;
  outcome_status: "verified" | "needs_followup" | "not_verified" | "escalated";
  evidence_file_id: string | null;
  created_at: string;
}

export interface FollowupCancelRequest {
  version: number;
  reason?: string | null;
}

export interface FollowupCompleteRequest {
  version: number;
  completed_at?: string | null;
  notes?: string | null;
  evidence_file_id?: string | null;
}

export interface FollowupCreate {
  due_at: string;
  notes?: string | null;
  reminder_recipient_user_id?: string | null;
}

export interface FollowupListResponse {
  items: Array<FollowupResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface FollowupResponse {
  id: string;
  recovery_case_id: string;
  farm_id: string;
  due_at: string;
  completed_at: string | null;
  status: "planned" | "completed" | "overdue" | "not_verified" | "cancelled";
  performed_by_user_id: string | null;
  verified_by_vet_id: string | null;
  verified_at: string | null;
  notes: string | null;
  evidence_file_id: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface FollowupVerificationRequest {
  version: number;
  notes?: string | null;
}

export interface FrameTrackingResult {
  frame_number: number;
  timestamp_seconds: number;
  animal_count: number;
  detections?: Array<AnimalDetection>;
}

export interface HTTPValidationError {
  detail?: Array<ValidationError>;
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  database_configured: boolean;
  supabase_configured: boolean;
}

export interface InterventionCreate {
  reproductive_event_id?: string | null;
  recovery_case_id?: string | null;
  intervention_type: string;
  clinical_reason: string;
  practitioner_user_id?: string | null;
  practitioner_reg_no?: string | null;
  pre_condition?: string | null;
  outcome?: string | null;
  prescription_file_id?: string | null;
  occurred_at: string;
}

export interface InterventionListResponse {
  items: Array<InterventionResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface InterventionResponse {
  id: string;
  animal_id: string;
  farm_id: string;
  reproductive_event_id: string | null;
  recovery_case_id: string | null;
  intervention_type: string;
  clinical_reason: string;
  practitioner_user_id: string;
  practitioner_reg_no: string | null;
  pre_condition: string | null;
  outcome: string | null;
  prescription_file_id: string | null;
  occurred_at: string;
  recorded_by_user_id: string;
  vet_verification_status: "not_verified" | "verified" | "flagged";
  verified_by_vet_id: string | null;
  verified_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface InterventionVerificationRequest {
  version: number;
  vet_verification_status: "verified" | "flagged";
}

export interface JobWelfareAssessmentResponse {
  job_id: string;
  video_id: string;
  assessed_at: string;
  total_tracks_assessed: number;
  status_counts: Record<string, number>;
  scoring_enabled?: boolean;
  assessments?: Array<AnimalWelfareAssessment>;
  note?: string;
}

export interface MediaFileCreate {
  purpose: "prescription" | "followup_evidence" | "field_check_evidence" | "calf_handover_photo" | "calf_survival_photo" | "passport_pdf";
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  sha256_checksum?: string | null;
}

export interface MediaFileResponse {
  id: string;
  farm_id: string;
  uploaded_by_user_id: string;
  storage_bucket: string;
  object_key: string;
  purpose: "prescription" | "followup_evidence" | "field_check_evidence" | "calf_handover_photo" | "calf_survival_photo" | "passport_pdf";
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  sha256_checksum: string | null;
  visibility: "private";
  status: "active" | "quarantined" | "deleted";
  created_at: string;
  updated_at: string;
}

export interface MediaSignedUrlResponse {
  media_id: string;
  storage_bucket: string;
  object_key: string;
  http_method: "PUT" | "GET";
  signed_url: string;
  token?: string | null;
  expires_in_seconds: number;
}

export interface MilkBatchCreate {
  batch_code: string;
  collection_period_start: string;
  collection_period_end: string;
  total_volume: number | string;
  volume_unit?: "litres" | "kg";
}

export interface MilkBatchListResponse {
  items: Array<MilkBatchResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface MilkBatchResponse {
  id: string;
  cooperative_id: string;
  batch_code: string;
  public_qr_code: string;
  collection_period_start: string;
  collection_period_end: string;
  total_volume: string;
  volume_unit: "litres" | "kg";
  status: "draft" | "published" | "withdrawn";
  published_at: string | null;
  published_by_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface NgoMembershipCreate {
  user_id: string;
  membership_role: "ngo_admin" | "ngo_staff";
}

export interface NgoMembershipListResponse {
  items: Array<NgoMembershipResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface NgoMembershipResponse {
  id: string;
  user_id: string;
  ngo_organization_id: string;
  membership_role: "ngo_admin" | "ngo_staff";
  status: "active" | "suspended" | "revoked";
  granted_by_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface NgoOrganizationCreate {
  name: string;
  registration_no?: string | null;
  region?: string | null;
  contact_name?: string | null;
  contact_phone?: string | null;
}

export interface NgoOrganizationListResponse {
  items: Array<NgoOrganizationResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface NgoOrganizationResponse {
  id: string;
  name: string;
  registration_no: string | null;
  region: string | null;
  contact_name: string | null;
  contact_phone: string | null;
  verification_status: "pending" | "verified" | "suspended" | "rejected";
  verified_by_user_id: string | null;
  verified_at: string | null;
  verification_note: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface NgoVerificationRequest {
  verification_status: "verified" | "suspended" | "rejected";
  verification_note?: string | null;
}

export interface ObservationWindow {
  requested_start_seconds?: number | null;
  requested_end_seconds?: number | null;
  actual_first_timestamp_seconds?: number | null;
  actual_last_timestamp_seconds?: number | null;
  span_seconds?: number;
}

export interface OverdueSyncResponse {
  overdue_followups_marked: number;
  overdue_cases_marked: number;
  reminders_created: number;
}

export interface PassportConsentCreate {
  recipient_user_id?: string | null;
  recipient_farm_id?: string | null;
  recipient_label?: string | null;
  shared_scope?: Record<string, unknown>;
  expires_at?: string | null;
}

export interface PassportConsentResponse {
  id: string;
  passport_id: string;
  animal_id: string;
  farm_id: string;
  granted_by_user_id: string;
  recipient_user_id: string | null;
  recipient_farm_id: string | null;
  recipient_label: string | null;
  shared_scope: Record<string, unknown>;
  status: "active" | "revoked" | "expired";
  granted_at: string;
  expires_at: string | null;
  revoked_at: string | null;
  revoked_by_user_id: string | null;
  revocation_reason: string | null;
}

export interface PassportConsentRevokeRequest {
  reason?: string | null;
}

export interface ProcessVideoRequest {
  frame_stride?: number | null;
  confidence_threshold?: number | null;
  iou_threshold?: number | null;
  image_size?: number | null;
  behavior_enabled?: boolean | null;
  show_behavior_overlay?: boolean | null;
}

export interface ProcessingSummary {
  job_id: string;
  video_id: string;
  farm_id?: string | null;
  output_video_id: string;
  output_video_path: string;
  status: "pending" | "processing" | "completed" | "failed";
  video_duration_seconds: number;
  original_fps: number;
  output_fps: number;
  resolution: string;
  width: number;
  height: number;
  frame_stride: number;
  total_frames_processed: number;
  total_detections: number;
  unique_tracking_ids: number;
  average_confidence?: number | null;
  behavior_enabled?: boolean;
  behavior_observations_count?: number;
  behavior_transitions_count?: number;
  unknown_behavior_percentage?: number | null;
  behavior_classification_methods?: Array<"heuristic" | "model">;
  processing_time_seconds: number;
  model_name: string;
  device_used: string;
  video_codec?: string;
  pipeline_version?: string;
  warnings?: Array<string>;
  limitations?: Array<string>;
}

export interface PublicMilkBatchResponse {
  batch_code: string;
  collection_period_start: string;
  collection_period_end: string;
  total_volume: string;
  volume_unit: "litres" | "kg";
  published_at: string;
  tier_aggregates: Array<PublicTierAggregate>;
  privacy_note: string;
}

export interface PublicTierAggregate {
  tier: "gold" | "silver" | "bronze" | "needs_support" | "not_verified";
  share_unit: "litres" | "kg" | "percent";
  total_share_value: string;
  share_percent: string;
}

export interface ReadinessResponse {
  status: string;
  database: string;
}

export interface RecoveryCaseCloseRequest {
  version: number;
  closure_note?: string | null;
}

export interface RecoveryCaseCreate {
  due_date: string;
  assigned_vet_id?: string | null;
  opened_at?: string | null;
}

export interface RecoveryCaseListResponse {
  items: Array<RecoveryCaseResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface RecoveryCaseResponse {
  id: string;
  animal_id: string;
  farm_id: string;
  linked_event_id: string;
  opened_at: string;
  due_date: string | null;
  status: "planned" | "completed" | "overdue" | "not_verified";
  assigned_vet_id: string | null;
  closed_at: string | null;
  closed_by_vet_id: string | null;
  closure_note: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface RecoveryCaseUpdate {
  version: number;
  due_date?: string | null;
  assigned_vet_id?: string | null;
  status?: "planned" | "not_verified" | null;
}

export interface ReminderJobListResponse {
  items: Array<ReminderJobResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface ReminderJobResponse {
  id: string;
  recovery_case_id: string;
  followup_id: string | null;
  farm_id: string;
  recipient_user_id: string;
  reminder_type: "upcoming_due" | "due_today" | "overdue_followup";
  scheduled_for: string;
  idempotency_key: string;
  status: "pending" | "dispatched" | "acknowledged" | "cancelled" | "failed";
  attempt_count: number;
  last_attempt_at: string | null;
  dispatched_at: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReproductiveEventCreate {
  event_type: "service_ai" | "pregnancy_check" | "calving" | "complication";
  occurred_at: string;
  notes?: string | null;
}

export interface ReproductiveEventListResponse {
  items: Array<ReproductiveEventResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface ReproductiveEventResponse {
  id: string;
  animal_id: string;
  farm_id: string;
  event_type: "service_ai" | "pregnancy_check" | "calving" | "complication";
  occurred_at: string;
  notes: string | null;
  created_by_user_id: string;
  vet_verification_status: "not_verified" | "verified" | "flagged";
  verified_by_vet_id: string | null;
  verified_at: string | null;
  verification_note: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface ReproductiveEventVerificationRequest {
  version: number;
  vet_verification_status: "verified" | "flagged";
  verification_note?: string | null;
}

export interface SharedWelfarePassportResponse {
  id: string;
  passport_code: string;
  snapshot_payload: Record<string, unknown>;
  status: "active" | "superseded" | "revoked";
  generated_at: string;
  expires_at: string | null;
}

export interface SmartShedBehaviorsResponse {
  job_id: string;
  video_id: string;
  farm_id?: string | null;
  total_observations: number;
  returned_observations: number;
  track_id_filter?: number | null;
  observations?: Array<BehaviorObservation>;
}

export interface SmartShedDetectionsResponse {
  job_id: string;
  video_id: string;
  farm_id?: string | null;
  total_frames: number;
  returned_frames: number;
  frames?: Array<FrameTrackingResult>;
}

export interface SmartShedJobResponse {
  job_id: string;
  video_id: string;
  farm_id?: string | null;
  status: "pending" | "processing" | "completed" | "failed";
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  error_message?: string | null;
  output_available?: boolean;
  behavior_available?: boolean;
  summary?: ProcessingSummary | null;
  storage_note?: string;
}

export interface SmartShedVideoMetadata {
  video_id: string;
  farm_id?: string | null;
  original_filename: string;
  stored_filename: string;
  file_size_bytes: number;
  duration_seconds: number;
  fps: number;
  total_frame_count: number;
  width: number;
  height: number;
  uploaded_at: string;
}

export interface TimelineEntry {
  entry_type: "reproductive_event" | "complication" | "transfer";
  entry_id: string;
  farm_id: string;
  occurred_at: string;
  summary: string;
  status?: string | null;
  parent_event_id?: string | null;
}

export interface UserProvisionRequest {
  full_name?: string | null;
  language_pref?: "en" | "hi" | "mr" | null;
}

export interface ValidationError {
  loc: Array<string | number>;
  msg: string;
  type: string;
  input?: unknown;
  ctx?: Record<string, unknown>;
}

export interface VideoBehaviorAnalytics {
  job_id: string;
  video_id: string;
  farm_id?: string | null;
  video_duration_seconds: number;
  total_temporary_tracking_ids: number;
  total_observed_animal_time_seconds: number;
  behavior_distribution_seconds: Record<string, number>;
  behavior_distribution_percent: Record<string, number>;
  total_transitions: number;
  unknown_observation_percentage: number;
  total_behavior_observations: number;
  classification_methods_used?: Array<"heuristic" | "model">;
  processing_duration_seconds: number;
  limitations?: Array<string>;
}

export interface WelfareAnalyticsResponse {
  generated_at: string;
  scope_job_id?: string | null;
  total_jobs_evaluated: number;
  total_tracks_assessed: number;
  status_counts: Record<string, number>;
  evidence_quality_counts: Record<string, number>;
  average_known_behavior_percent?: number | null;
  scoring_enabled?: boolean;
  top_insufficiency_reasons?: Array<string>;
  disclaimer?: string;
}

export interface WelfareEvidenceEvaluation {
  evidence_quality: "insufficient" | "low" | "moderate" | "high";
  is_sufficient_for_assessment: boolean;
  is_sufficient_for_alert: boolean;
  completeness_ratio: number;
  insufficiency_reasons?: Array<string>;
  quality_warnings?: Array<string>;
  classification_methods_used?: Array<"heuristic" | "model">;
}

export interface WelfareIndicatorResult {
  indicator: "resting_pattern" | "movement_pattern" | "feeding_activity" | "drinking_activity" | "inactivity" | "observation_reliability";
  display_name: string;
  status: "within_observed_norm" | "monitor" | "attention_required" | "unavailable";
  available: boolean;
  score?: number | null;
  weight?: number | null;
  observed_duration_seconds?: number | null;
  observed_percent?: number | null;
  longest_bout_seconds?: number | null;
  evidence_summary: string;
  explanation: string;
}

export interface WelfarePassportCreate {
  rule_version_id?: string | null;
  expires_at?: string | null;
  notes?: string | null;
}

export interface WelfarePassportResponse {
  id: string;
  animal_id: string;
  farm_id: string;
  passport_code: string;
  pdf_file_id: string | null;
  snapshot_payload: Record<string, unknown>;
  rule_version_id: string | null;
  status: "active" | "superseded" | "revoked";
  generated_by_user_id: string;
  generated_at: string;
  expires_at: string | null;
}

export interface WelfareRuleVersionCreate {
  version_code: string;
  name: string;
  active_principles: Array<string>;
  deferred_principles?: Array<string>;
  rule_config?: Record<string, unknown>;
  effective_from?: string | null;
  effective_to?: string | null;
}

export interface WelfareRuleVersionListResponse {
  items: Array<WelfareRuleVersionResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface WelfareRuleVersionResponse {
  id: string;
  version_code: string;
  name: string;
  status: "draft" | "approved" | "retired";
  active_principles: Array<string>;
  deferred_principles: Array<string>;
  rule_config: Record<string, unknown>;
  approved_by_user_id: string | null;
  approved_at: string | null;
  effective_from: string | null;
  effective_to: string | null;
  created_at: string;
  updated_at: string;
}

export interface WelfareTierCalculateRequest {
  rule_version_id: string;
  period_start: string;
  period_end: string;
  reproductive_health_score?: number | string | null;
  indicator_inputs?: Record<string, unknown>;
  confidence_score?: number | string | null;
  confidence_breakdown?: Record<string, unknown> | null;
  critical_floor_breached?: boolean;
  reasons?: Array<string>;
}

export interface WelfareTierListResponse {
  items: Array<WelfareTierResponse>;
  total: number;
  limit: number;
  offset: number;
}

export interface WelfareTierResponse {
  id: string;
  farm_id: string;
  rule_version_id: string;
  period_start: string;
  period_end: string;
  tier: "gold" | "silver" | "bronze" | "needs_support" | "not_verified";
  principle_scores: Record<string, unknown>;
  indicator_inputs: Record<string, unknown>;
  confidence_score: string | null;
  confidence_breakdown: Record<string, unknown> | null;
  reasons: Array<string>;
  critical_floor_breached: boolean;
  calculated_at: string;
  calculated_by_user_id: string | null;
  verified_by_user_id: string | null;
  verified_at: string | null;
}

export type AssistantLanguage = "en" | "hi" | "mr";
export type AssistantMessageRole = "user" | "assistant";

export interface AssistantHistoryMessage {
  role: AssistantMessageRole;
  content: string;
}

export interface AssistantChatRequest {
  message: string;
  language: AssistantLanguage;
  farm_id?: string | null;
  history: AssistantHistoryMessage[];
}

export interface AssistantChatResponse {
  reply: string;
  language: AssistantLanguage;
  provider: string;
  request_id: string;
  context_used?: boolean;
  citations?: string[];
  farm_id?: string | null;
}

export interface AssistantStatusResponse {
  enabled: boolean;
  configured: boolean;
  provider: string;
}

export interface AssistantTranscribeResponse {
  transcript: string;
  language: AssistantLanguage;
  provider: string;
  request_id: string;
}

export interface AssistantSpeakRequest {
  text: string;
  language: AssistantLanguage;
}
