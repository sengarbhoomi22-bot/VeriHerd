import { apiRequest, buildApiUrl, generateIdempotencyKey } from "@/lib/api-client";
import type * as T from "@/types/api";

export type PaginationParams = {
  limit?: number;
  offset?: number;
};

export const vatasaraApi = {
  system: {
    health: (signal?: AbortSignal) =>
      apiRequest<T.HealthResponse>("/health", { skipAuth: true, signal }),
    ready: (signal?: AbortSignal) =>
      apiRequest<T.ReadinessResponse>("/ready", { skipAuth: true, signal }),
  },

  auth: {
    me: (signal?: AbortSignal, opts?: { skipRefresh?: boolean }) =>
      apiRequest<T.CurrentUserResponse>("/auth/me", {
        signal,
        skipRefresh: opts?.skipRefresh,
      }),
    provision: (payload?: T.UserProvisionRequest, signal?: AbortSignal) =>
      apiRequest<T.CurrentUserResponse>("/auth/provision", {
        method: "POST",
        body: payload ?? {},
        signal,
        skipRefresh: true,
      }),
  },

  cooperatives: {
    list: (params?: PaginationParams, signal?: AbortSignal) =>
      apiRequest<T.CooperativeListResponse>("/cooperatives", {
        query: params,
        signal,
      }),
    get: (cooperativeId: string, signal?: AbortSignal) =>
      apiRequest<T.CooperativeResponse>(`/cooperatives/${cooperativeId}`, {
        signal,
      }),
    create: (payload: T.CooperativeCreate) =>
      apiRequest<T.CooperativeResponse>("/cooperatives", {
        method: "POST",
        body: payload,
      }),
    update: (cooperativeId: string, payload: T.CooperativeUpdate) =>
      apiRequest<T.CooperativeResponse>(`/cooperatives/${cooperativeId}`, {
        method: "PATCH",
        body: payload,
      }),
    listMemberships: (
      cooperativeId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.CooperativeMembershipListResponse>(
        `/cooperatives/${cooperativeId}/memberships`,
        { query: params, signal }
      ),
    createMembership: (
      cooperativeId: string,
      payload: T.CooperativeMembershipCreate
    ) =>
      apiRequest<T.CooperativeMembershipResponse>(
        `/cooperatives/${cooperativeId}/memberships`,
        { method: "POST", body: payload }
      ),
    updateMembership: (
      cooperativeId: string,
      membershipId: string,
      payload: T.CooperativeMembershipUpdate
    ) =>
      apiRequest<T.CooperativeMembershipResponse>(
        `/cooperatives/${cooperativeId}/memberships/${membershipId}`,
        { method: "PATCH", body: payload }
      ),
  },

  farms: {
    list: (params?: PaginationParams, signal?: AbortSignal) =>
      apiRequest<T.FarmListResponse>("/farms", { query: params, signal }),
    get: (farmId: string, signal?: AbortSignal) =>
      apiRequest<T.FarmResponse>(`/farms/${farmId}`, { signal }),
    create: (payload: T.FarmCreate) =>
      apiRequest<T.FarmResponse>("/farms", { method: "POST", body: payload }),
    update: (farmId: string, payload: T.FarmUpdate) =>
      apiRequest<T.FarmResponse>(`/farms/${farmId}`, {
        method: "PATCH",
        body: payload,
      }),
    listMemberships: (
      farmId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.FarmMembershipListResponse>(`/farms/${farmId}/memberships`, {
        query: params,
        signal,
      }),
    createMembership: (farmId: string, payload: T.FarmMembershipCreate) =>
      apiRequest<T.FarmMembershipResponse>(`/farms/${farmId}/memberships`, {
        method: "POST",
        body: payload,
      }),
    updateMembership: (
      farmId: string,
      membershipId: string,
      payload: T.FarmMembershipUpdate
    ) =>
      apiRequest<T.FarmMembershipResponse>(
        `/farms/${farmId}/memberships/${membershipId}`,
        { method: "PATCH", body: payload }
      ),
  },

  animals: {
    listForFarm: (
      farmId: string,
      params?: PaginationParams & { status?: string | null; species?: string | null },
      signal?: AbortSignal
    ) =>
      apiRequest<T.AnimalListResponse>(`/farms/${farmId}/animals`, {
        query: params,
        signal,
      }),
    register: (farmId: string, payload: T.AnimalCreate) =>
      apiRequest<T.AnimalResponse>(`/farms/${farmId}/animals`, {
        method: "POST",
        body: payload,
      }),
    get: (animalId: string, signal?: AbortSignal) =>
      apiRequest<T.AnimalResponse>(`/animals/${animalId}`, { signal }),
    update: (animalId: string, payload: T.AnimalUpdate) =>
      apiRequest<T.AnimalResponse>(`/animals/${animalId}`, {
        method: "PATCH",
        body: payload,
      }),
    timeline: (
      animalId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.AnimalTimelineResponse>(`/animals/${animalId}/timeline`, {
        query: params,
        signal,
      }),
    reportDeath: (animalId: string, payload: T.AnimalDeathReportRequest) =>
      apiRequest<T.AnimalResponse>(`/animals/${animalId}/report-death`, {
        method: "POST",
        body: payload,
      }),
    verifyDeath: (animalId: string, payload: T.AnimalDeathVerificationRequest) =>
      apiRequest<T.AnimalResponse>(`/animals/${animalId}/death-verification`, {
        method: "PATCH",
        body: payload,
      }),
    listTransfers: (
      animalId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.AnimalTransferListResponse>(
        `/animals/${animalId}/transfers`,
        { query: params, signal }
      ),
    initiateTransfer: (animalId: string, payload: T.AnimalTransferCreate) =>
      apiRequest<T.AnimalTransferResponse>(`/animals/${animalId}/transfers`, {
        method: "POST",
        body: payload,
      }),
    acceptTransfer: (transferId: string, payload: T.AnimalTransferActionRequest) =>
      apiRequest<T.AnimalTransferResponse>(
        `/animal-transfers/${transferId}/accept`,
        { method: "POST", body: payload }
      ),
    rejectTransfer: (transferId: string, payload: T.AnimalTransferActionRequest) =>
      apiRequest<T.AnimalTransferResponse>(
        `/animal-transfers/${transferId}/reject`,
        { method: "POST", body: payload }
      ),
    cancelTransfer: (transferId: string, payload: T.AnimalTransferActionRequest) =>
      apiRequest<T.AnimalTransferResponse>(
        `/animal-transfers/${transferId}/cancel`,
        { method: "POST", body: payload }
      ),
  },

  reproduction: {
    listComplicationCategories: (
      params?: PaginationParams & { include_inactive?: boolean },
      signal?: AbortSignal
    ) =>
      apiRequest<T.ComplicationCategoryListResponse>(
        "/complication-categories",
        { query: params, signal }
      ),
    createComplicationCategory: (payload: T.ComplicationCategoryCreate) =>
      apiRequest<T.ComplicationCategoryResponse>("/complication-categories", {
        method: "POST",
        body: payload,
      }),
    updateComplicationCategory: (
      categoryId: string,
      payload: T.ComplicationCategoryUpdate
    ) =>
      apiRequest<T.ComplicationCategoryResponse>(
        `/complication-categories/${categoryId}`,
        { method: "PATCH", body: payload }
      ),
    listEvents: (
      animalId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.ReproductiveEventListResponse>(
        `/animals/${animalId}/reproductive-events`,
        { query: params, signal }
      ),
    createEvent: (
      animalId: string,
      payload: T.ReproductiveEventCreate,
      idempotencyKey = generateIdempotencyKey("repro")
    ) =>
      apiRequest<T.ReproductiveEventResponse>(
        `/animals/${animalId}/reproductive-events`,
        { method: "POST", body: payload, idempotencyKey }
      ),
    getEvent: (eventId: string, signal?: AbortSignal) =>
      apiRequest<T.ReproductiveEventResponse>(
        `/reproductive-events/${eventId}`,
        { signal }
      ),
    verifyEvent: (
      eventId: string,
      payload: T.ReproductiveEventVerificationRequest
    ) =>
      apiRequest<T.ReproductiveEventResponse>(
        `/reproductive-events/${eventId}/verification`,
        { method: "PATCH", body: payload }
      ),
    listComplications: (eventId: string, signal?: AbortSignal) =>
      apiRequest<T.ComplicationListResponse>(
        `/reproductive-events/${eventId}/complications`,
        { signal }
      ),
    createComplication: (eventId: string, payload: T.ComplicationCreate) =>
      apiRequest<T.ComplicationResponse>(
        `/reproductive-events/${eventId}/complications`,
        { method: "POST", body: payload }
      ),
    verifyComplication: (
      complicationId: string,
      payload: T.ComplicationVerificationRequest
    ) =>
      apiRequest<T.ComplicationResponse>(
        `/complications/${complicationId}/verification`,
        { method: "PATCH", body: payload }
      ),
  },

  recovery: {
    openCase: (eventId: string, payload: T.RecoveryCaseCreate) =>
      apiRequest<T.RecoveryCaseResponse>(
        `/reproductive-events/${eventId}/recovery-cases`,
        { method: "POST", body: payload }
      ),
    listFarmCases: (
      farmId: string,
      params?: PaginationParams & {
        status?: string | null;
        due_date?: string | null;
        animal_id?: string | null;
      },
      signal?: AbortSignal
    ) =>
      apiRequest<T.RecoveryCaseListResponse>(`/farms/${farmId}/recovery-cases`, {
        query: params,
        signal,
      }),
    getCase: (caseId: string, signal?: AbortSignal) =>
      apiRequest<T.RecoveryCaseResponse>(`/recovery-cases/${caseId}`, {
        signal,
      }),
    updateCase: (caseId: string, payload: T.RecoveryCaseUpdate) =>
      apiRequest<T.RecoveryCaseResponse>(`/recovery-cases/${caseId}`, {
        method: "PATCH",
        body: payload,
      }),
    closeCase: (caseId: string, payload: T.RecoveryCaseCloseRequest) =>
      apiRequest<T.RecoveryCaseResponse>(`/recovery-cases/${caseId}/close`, {
        method: "POST",
        body: payload,
      }),
    listFollowups: (
      caseId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.FollowupListResponse>(
        `/recovery-cases/${caseId}/followups`,
        { query: params, signal }
      ),
    scheduleFollowup: (
      caseId: string,
      payload: T.FollowupCreate,
      idempotencyKey = generateIdempotencyKey("followup")
    ) =>
      apiRequest<T.FollowupResponse>(`/recovery-cases/${caseId}/followups`, {
        method: "POST",
        body: payload,
        idempotencyKey,
      }),
    completeFollowup: (
      followupId: string,
      payload: T.FollowupCompleteRequest
    ) =>
      apiRequest<T.FollowupResponse>(`/followups/${followupId}/complete`, {
        method: "POST",
        body: payload,
      }),
    cancelFollowup: (followupId: string, payload: T.FollowupCancelRequest) =>
      apiRequest<T.FollowupResponse>(`/followups/${followupId}/cancel`, {
        method: "POST",
        body: payload,
      }),
    verifyFollowup: (
      followupId: string,
      payload: T.FollowupVerificationRequest
    ) =>
      apiRequest<T.FollowupResponse>(`/followups/${followupId}/verification`, {
        method: "PATCH",
        body: payload,
      }),
    listReminders: (
      farmId: string,
      params?: PaginationParams & { status?: string | null },
      signal?: AbortSignal
    ) =>
      apiRequest<T.ReminderJobListResponse>(`/farms/${farmId}/reminders`, {
        query: params,
        signal,
      }),
    syncOverdueReminders: (farmId: string) =>
      apiRequest<T.OverdueSyncResponse>(
        `/farms/${farmId}/reminders/sync-overdue`,
        { method: "POST" }
      ),
    acknowledgeReminder: (reminderId: string) =>
      apiRequest<T.ReminderJobResponse>(
        `/reminders/${reminderId}/acknowledge`,
        { method: "POST" }
      ),
  },

  media: {
    registerMetadata: (farmId: string, payload: T.MediaFileCreate) =>
      apiRequest<T.MediaFileResponse>(`/farms/${farmId}/media`, {
        method: "POST",
        body: payload,
      }),
    getMetadata: (mediaId: string, signal?: AbortSignal) =>
      apiRequest<T.MediaFileResponse>(`/media/${mediaId}`, { signal }),
    createUploadUrl: (mediaId: string) =>
      apiRequest<T.MediaSignedUrlResponse>(`/media/${mediaId}/upload-url`, {
        method: "POST",
      }),
    getDownloadUrl: (mediaId: string, expiresIn = 300) =>
      apiRequest<T.MediaSignedUrlResponse>(`/media/${mediaId}/download-url`, {
        query: { expires_in: expiresIn },
      }),
    delete: (mediaId: string) =>
      apiRequest<T.MediaFileResponse>(`/media/${mediaId}`, {
        method: "DELETE",
      }),
    uploadBinaryToSignedUrl: async (
      signedUrl: string,
      httpMethod: "PUT" | "GET",
      file: File
    ): Promise<void> => {
      const res = await fetch(signedUrl, {
        method: httpMethod,
        headers: {
          "Content-Type": file.type || "application/octet-stream",
        },
        body: file,
      });
      if (!res.ok) {
        throw new Error(`Storage upload failed with HTTP ${res.status}.`);
      }
    },
  },

  interventions: {
    listForAnimal: (
      animalId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.InterventionListResponse>(
        `/animals/${animalId}/interventions`,
        { query: params, signal }
      ),
    create: (animalId: string, payload: T.InterventionCreate) =>
      apiRequest<T.InterventionResponse>(
        `/animals/${animalId}/interventions`,
        { method: "POST", body: payload }
      ),
    verify: (
      interventionId: string,
      payload: T.InterventionVerificationRequest
    ) =>
      apiRequest<T.InterventionResponse>(
        `/interventions/${interventionId}/verification`,
        { method: "PATCH", body: payload }
      ),
    listDrugDeclarations: (
      farmId: string,
      params?: PaginationParams & {
        declaration_type?: string | null;
        verification_status?: string | null;
      },
      signal?: AbortSignal
    ) =>
      apiRequest<T.DrugDeclarationListResponse>(
        `/farms/${farmId}/drug-declarations`,
        { query: params, signal }
      ),
    createDrugDeclaration: (
      farmId: string,
      payload: T.DrugDeclarationCreate
    ) =>
      apiRequest<T.DrugDeclarationResponse>(
        `/farms/${farmId}/drug-declarations`,
        { method: "POST", body: payload }
      ),
    verifyDrugDeclaration: (
      declarationId: string,
      payload: T.DrugDeclarationVerificationRequest
    ) =>
      apiRequest<T.DrugDeclarationResponse>(
        `/drug-declarations/${declarationId}/verification`,
        { method: "PATCH", body: payload }
      ),
  },

  welfare: {
    listRuleVersions: (params?: PaginationParams, signal?: AbortSignal) =>
      apiRequest<T.WelfareRuleVersionListResponse>("/welfare-rule-versions", {
        query: params,
        signal,
      }),
    createRuleVersion: (payload: T.WelfareRuleVersionCreate) =>
      apiRequest<T.WelfareRuleVersionResponse>("/welfare-rule-versions", {
        method: "POST",
        body: payload,
      }),
    approveRuleVersion: (ruleVersionId: string) =>
      apiRequest<T.WelfareRuleVersionResponse>(
        `/welfare-rule-versions/${ruleVersionId}/approve`,
        { method: "PATCH" }
      ),
    listFarmTiers: (
      farmId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.WelfareTierListResponse>(`/farms/${farmId}/welfare-tiers`, {
        query: params,
        signal,
      }),
    calculateTier: (farmId: string, payload: T.WelfareTierCalculateRequest) =>
      apiRequest<T.WelfareTierResponse>(
        `/farms/${farmId}/welfare-tiers/calculate`,
        { method: "POST", body: payload }
      ),
  },

  passports: {
    listFieldChecks: (
      farmId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.FieldCheckListResponse>(`/farms/${farmId}/field-checks`, {
        query: params,
        signal,
      }),
    createFieldCheck: (
      farmId: string,
      payload: T.FieldCheckCreate,
      idempotencyKey = generateIdempotencyKey("fieldcheck")
    ) =>
      apiRequest<T.FieldCheckResponse>(`/farms/${farmId}/field-checks`, {
        method: "POST",
        body: payload,
        idempotencyKey,
      }),
    generatePassport: (animalId: string, payload: T.WelfarePassportCreate) =>
      apiRequest<T.WelfarePassportResponse>(`/animals/${animalId}/passports`, {
        method: "POST",
        body: payload,
      }),
    getPassport: (passportId: string, signal?: AbortSignal) =>
      apiRequest<T.WelfarePassportResponse | T.SharedWelfarePassportResponse>(
        `/passports/${passportId}`,
        { signal }
      ),
    grantConsent: (passportId: string, payload: T.PassportConsentCreate) =>
      apiRequest<T.PassportConsentResponse>(
        `/passports/${passportId}/consents`,
        { method: "POST", body: payload }
      ),
    revokeConsent: (consentId: string, payload: T.PassportConsentRevokeRequest) =>
      apiRequest<T.PassportConsentResponse>(
        `/passport-consents/${consentId}/revoke`,
        { method: "POST", body: payload }
      ),
  },

  calfcare: {
    listNgos: (params?: PaginationParams, signal?: AbortSignal) =>
      apiRequest<T.NgoOrganizationListResponse>("/ngo-organizations", {
        query: params,
        signal,
      }),
    registerNgo: (payload: T.NgoOrganizationCreate) =>
      apiRequest<T.NgoOrganizationResponse>("/ngo-organizations", {
        method: "POST",
        body: payload,
      }),
    verifyNgo: (ngoId: string, payload: T.NgoVerificationRequest) =>
      apiRequest<T.NgoOrganizationResponse>(
        `/ngo-organizations/${ngoId}/verification`,
        { method: "PATCH", body: payload }
      ),
    listNgoMemberships: (
      ngoId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.NgoMembershipListResponse>(
        `/ngo-organizations/${ngoId}/memberships`,
        { query: params, signal }
      ),
    addNgoMembership: (ngoId: string, payload: T.NgoMembershipCreate) =>
      apiRequest<T.NgoMembershipResponse>(
        `/ngo-organizations/${ngoId}/memberships`,
        { method: "POST", body: payload }
      ),
    listFarmCalves: (
      farmId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.CalfListResponse>(`/farms/${farmId}/calves`, {
        query: params,
        signal,
      }),
    registerCalf: (farmId: string, payload: T.CalfCreate) =>
      apiRequest<T.CalfResponse>(`/farms/${farmId}/calves`, {
        method: "POST",
        body: payload,
      }),
    listCalfForAdoption: (calfId: string, payload: T.CalfAdoptionCreate) =>
      apiRequest<T.CalfAdoptionResponse>(`/calves/${calfId}/adoptions`, {
        method: "POST",
        body: payload,
      }),
    listAdoptions: (params?: PaginationParams, signal?: AbortSignal) =>
      apiRequest<T.CalfAdoptionListResponse>("/calf-adoptions", {
        query: params,
        signal,
      }),
    claimAdoption: (adoptionId: string, payload: T.CalfAdoptionClaimRequest) =>
      apiRequest<T.CalfAdoptionResponse>(
        `/calf-adoptions/${adoptionId}/claim`,
        { method: "POST", body: payload }
      ),
    recordHandover: (
      adoptionId: string,
      payload: T.CalfAdoptionHandoverRequest
    ) =>
      apiRequest<T.CalfAdoptionResponse>(
        `/calf-adoptions/${adoptionId}/handover`,
        { method: "POST", body: payload }
      ),
    recordSurvivalCheck: (
      adoptionId: string,
      payload: T.CalfAdoptionSurvivalCheckRequest
    ) =>
      apiRequest<T.CalfAdoptionResponse>(
        `/calf-adoptions/${adoptionId}/survival-check`,
        { method: "POST", body: payload }
      ),
  },

  traceability: {
    listBonusRuns: (
      cooperativeId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.BonusRunListResponse>(
        `/cooperatives/${cooperativeId}/bonus-runs`,
        { query: params, signal }
      ),
    createBonusRun: (cooperativeId: string, payload: T.BonusRunCreate) =>
      apiRequest<T.BonusRunResponse>(
        `/cooperatives/${cooperativeId}/bonus-runs`,
        { method: "POST", body: payload }
      ),
    getBonusRunDetail: (runId: string, signal?: AbortSignal) =>
      apiRequest<T.BonusRunDetailResponse>(`/bonus-runs/${runId}`, { signal }),
    calculateBonusRun: (runId: string, payload: T.BonusRunCalculateRequest) =>
      apiRequest<T.BonusRunDetailResponse>(`/bonus-runs/${runId}/calculate`, {
        method: "POST",
        body: payload,
      }),
    approveBonusRun: (runId: string, payload: T.BonusRunApproveRequest) =>
      apiRequest<T.BonusRunResponse>(`/bonus-runs/${runId}/approve`, {
        method: "POST",
        body: payload,
      }),
    listMilkBatches: (
      cooperativeId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.MilkBatchListResponse>(
        `/cooperatives/${cooperativeId}/milk-batches`,
        { query: params, signal }
      ),
    createMilkBatch: (cooperativeId: string, payload: T.MilkBatchCreate) =>
      apiRequest<T.MilkBatchResponse>(
        `/cooperatives/${cooperativeId}/milk-batches`,
        { method: "POST", body: payload }
      ),
    addBatchFarmShare: (batchId: string, payload: T.BatchFarmShareInput) =>
      apiRequest<T.BatchFarmShareResponse>(`/milk-batches/${batchId}/shares`, {
        method: "POST",
        body: payload,
      }),
    publishMilkBatch: (batchId: string) =>
      apiRequest<T.MilkBatchResponse>(`/milk-batches/${batchId}/publish`, {
        method: "POST",
      }),
    getPublicMilkBatch: (publicQrCode: string, signal?: AbortSignal) =>
      apiRequest<T.PublicMilkBatchResponse>(
        `/public/milk-batches/${encodeURIComponent(publicQrCode)}`,
        { skipAuth: true, signal }
      ),
  },

  ai: {
    listSummaries: (
      animalId: string,
      params?: PaginationParams,
      signal?: AbortSignal
    ) =>
      apiRequest<T.AiSummaryListResponse>(`/animals/${animalId}/ai-summaries`, {
        query: params,
        signal,
      }),
    generateSummary: (animalId: string, payload: T.AiSummaryCreate) =>
      apiRequest<T.AiSummaryResponse>(`/animals/${animalId}/ai-summaries`, {
        method: "POST",
        body: payload,
      }),
  },

  smartShed: {
    uploadVideo: (farmId: string, file: File) => {
      const formData = new FormData();
      formData.append("file", file);
      return apiRequest<T.SmartShedVideoMetadata>("/smart-shed/videos/upload", {
        method: "POST",
        query: { farm_id: farmId },
        formData,
      });
    },
    getVideoMetadata: (videoId: string, signal?: AbortSignal) =>
      apiRequest<T.SmartShedVideoMetadata>(`/smart-shed/videos/${videoId}`, {
        signal,
      }),
    processVideo: (videoId: string, options?: T.ProcessVideoRequest) =>
      apiRequest<T.SmartShedJobResponse>(
        `/smart-shed/videos/${videoId}/process`,
        { method: "POST", body: options ?? {} }
      ),
    getJobStatus: (jobId: string, signal?: AbortSignal) =>
      apiRequest<T.SmartShedJobResponse>(`/smart-shed/jobs/${jobId}`, {
        signal,
      }),
    getJobDetections: (
      jobId: string,
      params?: { offset?: number; limit?: number },
      signal?: AbortSignal
    ) =>
      apiRequest<T.SmartShedDetectionsResponse>(
        `/smart-shed/jobs/${jobId}/detections`,
        { query: params, signal }
      ),
    getJobOutputBlob: (jobId: string, signal?: AbortSignal) =>
      apiRequest<Blob>(`/smart-shed/jobs/${jobId}/output`, {
        responseType: "blob",
        signal,
      }),
    getJobOutputUrl: (jobId: string) =>
      buildApiUrl(`/smart-shed/jobs/${jobId}/output`),
    getJobBehaviors: (
      jobId: string,
      params?: { offset?: number; limit?: number; track_id?: number },
      signal?: AbortSignal
    ) =>
      apiRequest<T.SmartShedBehaviorsResponse>(
        `/smart-shed/jobs/${jobId}/behaviors`,
        { query: params, signal }
      ),
    getAnimalTimeline: (jobId: string, trackId: number, signal?: AbortSignal) =>
      apiRequest<T.AnimalBehaviorTimeline>(
        `/smart-shed/jobs/${jobId}/animals/${trackId}/timeline`,
        { signal }
      ),
    getJobAnalytics: (jobId: string, signal?: AbortSignal) =>
      apiRequest<T.VideoBehaviorAnalytics>(
        `/smart-shed/jobs/${jobId}/analytics`,
        { signal }
      ),
    getAnimalWelfare: (
      trackId: number,
      params: {
        job_id: string;
        window_start?: number;
        window_end?: number;
        min_duration_seconds?: number;
        enable_scoring?: boolean;
      },
      signal?: AbortSignal
    ) =>
      apiRequest<T.AnimalWelfareAssessment>(
        `/smart-shed/animals/${trackId}/welfare`,
        { query: params, signal }
      ),
    getJobWelfare: (
      jobId: string,
      params?: {
        window_start?: number;
        window_end?: number;
        min_duration_seconds?: number;
        enable_scoring?: boolean;
      },
      signal?: AbortSignal
    ) =>
      apiRequest<T.JobWelfareAssessmentResponse>(
        `/smart-shed/jobs/${jobId}/welfare`,
        { query: params, signal }
      ),
    getWelfareAnalytics: (
      params?: {
        farm_id?: string;
        job_id?: string;
        min_duration_seconds?: number;
        enable_scoring?: boolean;
      },
      signal?: AbortSignal
    ) =>
      apiRequest<T.WelfareAnalyticsResponse>("/smart-shed/analytics/welfare", {
        query: params,
        signal,
      }),
  },

  assistant: {
    status: (signal?: AbortSignal) =>
      apiRequest<T.AssistantStatusResponse>("/assistant/status", { signal }),
    chat: (payload: T.AssistantChatRequest, signal?: AbortSignal) =>
      apiRequest<T.AssistantChatResponse>("/assistant/chat", {
        method: "POST",
        body: payload,
        signal,
      }),
    transcribe: (
      params: {
        audio: Blob;
        language: T.AssistantLanguage;
        durationSeconds?: number;
      },
      signal?: AbortSignal
    ) => {
      const formData = new FormData();
      const mime = params.audio.type || "audio/webm";
      const ext = mime.includes("mp4")
        ? "mp4"
        : mime.includes("ogg")
        ? "ogg"
        : mime.includes("wav")
        ? "wav"
        : "webm";
      formData.append("audio", params.audio, `voice.${ext}`);
      formData.append("language", params.language);
      if (typeof params.durationSeconds === "number") {
        formData.append("duration_seconds", params.durationSeconds.toFixed(2));
      }
      return apiRequest<T.AssistantTranscribeResponse>("/assistant/transcribe", {
        method: "POST",
        formData,
        signal,
      });
    },
    speak: (payload: T.AssistantSpeakRequest, signal?: AbortSignal) =>
      apiRequest<Blob>("/assistant/speak", {
        method: "POST",
        body: payload,
        responseType: "blob",
        signal,
      }),
  },
};
