/**
 * Centralized Vatasara product branding constants.
 * Visual tokens (colors, typography, spacing) live in `src/app/globals.css`
 * and follow `design_new.md`.
 */
export const BRAND = {
  name: "Vatasara",
  subtitle: "ReproCare 360",
  fullName: "Vatasara – ReproCare 360",
  title: "Vatasara – ReproCare 360 | Ethical Dairy Welfare Platform",
  description:
    "Connected reproductive care, recovery tracking, explainable animal welfare assessments, calf care, Smart Shed monitoring, and milk batch traceability.",
  storagePrefix: "vatasara",
  /** Read-only fallback prefix retained so existing sessions survive the rebrand. */
  legacyStoragePrefix: "veriherd",
} as const;
