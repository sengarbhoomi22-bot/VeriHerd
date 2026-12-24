/**
 * Centralized frontend configuration driven by environment variables.
 * Prepared for future FastAPI backend integration under /api/v1.
 */
export const APP_CONFIG = {
  appName: "VeriHerd",
  platformSubtitle: "ReproCare 360",
  apiBaseUrl:
    process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1",
  appMode: (process.env.NEXT_PUBLIC_APP_MODE ?? "demo") as "demo" | "live",
  isDemoMode: (process.env.NEXT_PUBLIC_APP_MODE ?? "demo") !== "live",
  referenceDateIso: "2026-12-23",
} as const;
