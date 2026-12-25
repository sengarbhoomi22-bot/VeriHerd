/**
 * Centralized frontend configuration driven by environment variables.
 * Connects to the VeriHerd FastAPI backend under /api/v1 and Supabase Auth (ES256).
 */
export const APP_CONFIG = {
  appName: "VeriHerd",
  platformSubtitle: "ReproCare 360",
  apiBaseUrl: (
    process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1"
  ).replace(/\/+$/, ""),
  supabaseUrl: (process.env.NEXT_PUBLIC_SUPABASE_URL ?? "").replace(/\/+$/, ""),
  supabaseAnonKey: process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "",
  demoEmail: process.env.NEXT_PUBLIC_DEMO_EMAIL ?? "",
  demoPassword: process.env.NEXT_PUBLIC_DEMO_PASSWORD ?? "",
} as const;
