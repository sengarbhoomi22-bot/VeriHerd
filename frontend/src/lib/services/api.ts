import { APP_CONFIG } from "@/lib/config";
import {
  COOPERATIVES,
  FARMS,
  ANIMALS,
  REPRODUCTIVE_EVENTS,
  RECOVERY_CASES,
  VET_FOLLOW_UPS,
  SHED_CAMERAS,
  BEHAVIOR_OBSERVATIONS,
  WELFARE_ASSESSMENTS,
  ALERTS,
  MALE_CALVES,
  ADOPTION_APPLICATIONS,
  MILK_BATCHES,
  INITIAL_ACTIVITIES,
  VETERINARIANS,
} from "@/data/mock-data";

/**
 * Data Access Service Layer (Frontend Prototype Stage).
 *
 * No fake network calls are performed during this phase.
 * Each method cleanly separates data access from UI components so that
 * when the FastAPI backend (/api/v1) exposes domain routers, only this
 * module needs to swap from local demo fixtures to authenticated fetch calls.
 */
export const veriHerdService = {
  getConfig() {
    return {
      apiBaseUrl: APP_CONFIG.apiBaseUrl,
      mode: APP_CONFIG.appMode,
      healthEndpoint: `${APP_CONFIG.apiBaseUrl}/health`,
    };
  },

  getInitialDataset() {
    return {
      cooperatives: COOPERATIVES,
      farms: FARMS,
      animals: ANIMALS,
      reproductiveEvents: REPRODUCTIVE_EVENTS,
      recoveryCases: RECOVERY_CASES,
      vetFollowUps: VET_FOLLOW_UPS,
      shedCameras: SHED_CAMERAS,
      behaviorObservations: BEHAVIOR_OBSERVATIONS,
      welfareAssessments: WELFARE_ASSESSMENTS,
      alerts: ALERTS,
      maleCalves: MALE_CALVES,
      adoptionApplications: ADOPTION_APPLICATIONS,
      milkBatches: MILK_BATCHES,
      activities: INITIAL_ACTIVITIES,
      veterinarians: VETERINARIANS,
    };
  },
};
