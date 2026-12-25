/**
 * Pure Supabase GoTrue REST authentication helpers.
 *
 * Security invariants:
 * - Uses only the public client `supabaseAnonKey` (never `SUPABASE_SERVICE_ROLE_KEY`).
 * - Never trusts Supabase `user_metadata` or `app_metadata` for roles or permissions.
 * - Normalizes non-JSON, network, and GoTrue error responses into safe, actionable messages.
 * - Never logs passwords, tokens, or recovery secrets.
 */

export interface SupabaseAuthConfig {
  supabaseUrl: string;
  supabaseAnonKey: string;
}

export interface SupabaseSessionTokens {
  accessToken: string;
  refreshToken: string | null;
  email: string | null;
}

export type SupabaseSignUpOutcome =
  | {
      status: "authenticated";
      accessToken: string;
      refreshToken: string | null;
      email: string;
      message: string;
    }
  | {
      status: "confirmation_required";
      email: string;
      message: string;
      possibleDuplicate?: boolean;
    };

export interface SupabaseErrorPayload {
  error?: string;
  error_code?: string;
  error_description?: string;
  msg?: string;
  message?: string;
}

export type AuthCallbackResult =
  | { kind: "none" }
  | { kind: "error"; message: string }
  | {
      kind: "session";
      type: "recovery" | "signup" | "magiclink" | "email_change" | "other";
      accessToken: string;
      refreshToken: string | null;
    };

type FetchFn = typeof fetch;

const _DEFAULT_TIMEOUT_ERROR = "Unable to reach the authentication service. Please try again.";

export function sanitizeNextPath(raw: string | null | undefined): string {
  if (!raw || typeof raw !== "string") return "/dashboard";
  if (!raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) {
    return "/dashboard";
  }
  const pathOnly = raw.split("?", 1)[0].split("#", 1)[0];
  if (pathOnly === "/login" || pathOnly.startsWith("/login/")) {
    return "/dashboard";
  }
  return raw;
}

export function parseAuthCallbackHash(hash: string): AuthCallbackResult {
  if (!hash || hash.length <= 1) return { kind: "none" };
  const raw = hash.startsWith("#") ? hash.slice(1) : hash;
  const params = new URLSearchParams(raw);

  const errorCode = (params.get("error_code") || "").toLowerCase();
  const errorDesc = params.get("error_description") || params.get("error") || "";
  if (errorCode || errorDesc) {
    if (errorCode === "otp_expired" || errorDesc.toLowerCase().includes("expired")) {
      return {
        kind: "error",
        message: "This verification or password-reset link has expired. Please request a new link.",
      };
    }
    return {
      kind: "error",
      message: errorDesc.replace(/\+/g, " ") || "Authentication link is invalid or already used.",
    };
  }

  const accessToken = params.get("access_token");
  if (!accessToken || !accessToken.trim()) {
    return { kind: "none" };
  }

  const refreshToken = params.get("refresh_token");
  const rawType = (params.get("type") || "").toLowerCase();
  const type: "recovery" | "signup" | "magiclink" | "email_change" | "other" =
    rawType === "recovery" ||
    rawType === "signup" ||
    rawType === "magiclink" ||
    rawType === "email_change"
      ? rawType
      : "other";

  return {
    kind: "session",
    type,
    accessToken: accessToken.trim(),
    refreshToken: refreshToken && refreshToken.trim() ? refreshToken.trim() : null,
  };
}

export function mapSupabaseAuthError(
  status: number,
  data: SupabaseErrorPayload,
  context: "signin" | "signup" | "refresh" | "recover" | "reset"
): string {
  const code = (data.error_code || data.error || "").toLowerCase();
  const rawMessage = data.error_description || data.msg || data.message || "";
  const normalized = rawMessage.toLowerCase();

  if (status === 429 || code === "over_request_rate_limit" || normalized.includes("rate limit")) {
    return "Too many attempts. Please wait a moment and try again.";
  }

  if (context === "signin") {
    if (
      code === "invalid_credentials" ||
      normalized.includes("invalid login credentials") ||
      normalized.includes("invalid email or password")
    ) {
      return "Incorrect email or password. Please check your credentials and try again.";
    }
    if (code === "email_not_confirmed" || normalized.includes("email not confirmed")) {
      return "Your email address has not been verified yet. Check your inbox for the verification link.";
    }
    if (code === "user_banned" || normalized.includes("user is banned")) {
      return "This account has been disabled. Contact your administrator for assistance.";
    }
    return rawMessage || "Unable to sign in. Please check your credentials and try again.";
  }

  if (context === "signup") {
    if (code === "signup_disabled" || normalized.includes("signups not allowed")) {
      return "Public account registration is currently disabled.";
    }
    if (
      code === "user_already_exists" ||
      normalized.includes("already registered") ||
      normalized.includes("already exists")
    ) {
      return "An account with this email already exists. Please sign in instead.";
    }
    if (code === "weak_password" || normalized.includes("password should be")) {
      return rawMessage || "Password does not meet minimum security requirements (at least 8 characters).";
    }
    return rawMessage || "Unable to create account.";
  }

  if (context === "recover") {
    return rawMessage || "Unable to send password recovery email right now.";
  }

  if (context === "reset") {
    if (status === 401 || status === 403 || code === "bad_jwt" || normalized.includes("expired")) {
      return "Your password reset link has expired or is invalid. Please request a new reset email.";
    }
    if (code === "same_password" || normalized.includes("should be different")) {
      return "Please choose a new password different from your current password.";
    }
    if (code === "weak_password" || normalized.includes("password should be")) {
      return rawMessage || "Password does not meet minimum security requirements (at least 8 characters).";
    }
    return rawMessage || "Unable to update password. Please try again.";
  }

  return rawMessage || "Your session could not be refreshed. Please sign in again.";
}

function assertConfigured(cfg: SupabaseAuthConfig): { url: string; key: string } {
  const url = cfg.supabaseUrl.trim().replace(/\/+$/, "");
  const key = cfg.supabaseAnonKey.trim();
  if (!url || !key) {
    throw new Error(
      "Supabase Auth is not configured (NEXT_PUBLIC_SUPABASE_URL / NEXT_PUBLIC_SUPABASE_ANON_KEY)."
    );
  }
  return { url, key };
}

async function safeJson<T>(res: Response): Promise<T> {
  try {
    return (await res.json()) as T;
  } catch {
    return {} as T;
  }
}

export async function supabaseSignInWithPassword(
  cfg: SupabaseAuthConfig,
  email: string,
  password: string,
  fetchImpl: FetchFn = fetch
): Promise<SupabaseSessionTokens> {
  const { url, key } = assertConfigured(cfg);
  let res: Response;
  try {
    res = await fetchImpl(`${url}/auth/v1/token?grant_type=password`, {
      method: "POST",
      headers: { "Content-Type": "application/json", apikey: key },
      body: JSON.stringify({ email, password }),
    });
  } catch {
    throw new Error(_DEFAULT_TIMEOUT_ERROR);
  }

  const data = await safeJson<
    SupabaseErrorPayload & {
      access_token?: string;
      refresh_token?: string;
      user?: { email?: string };
    }
  >(res);

  if (!res.ok || !data.access_token) {
    throw new Error(mapSupabaseAuthError(res.status, data, "signin"));
  }

  return {
    accessToken: data.access_token,
    refreshToken: data.refresh_token ?? null,
    email: data.user?.email ?? email,
  };
}

export async function supabaseSignUpWithPassword(
  cfg: SupabaseAuthConfig,
  fullName: string,
  email: string,
  password: string,
  emailRedirectTo?: string,
  fetchImpl: FetchFn = fetch
): Promise<SupabaseSignUpOutcome> {
  const { url, key } = assertConfigured(cfg);
  const endpoint = emailRedirectTo
    ? `${url}/auth/v1/signup?redirect_to=${encodeURIComponent(emailRedirectTo)}`
    : `${url}/auth/v1/signup`;

  let res: Response;
  try {
    res = await fetchImpl(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json", apikey: key },
      body: JSON.stringify({
        email,
        password,
        data: { full_name: fullName },
      }),
    });
  } catch {
    throw new Error(_DEFAULT_TIMEOUT_ERROR);
  }

  const data = await safeJson<
    SupabaseErrorPayload & {
      access_token?: string;
      refresh_token?: string;
      user?: { email?: string; identities?: unknown[] };
    }
  >(res);

  if (!res.ok) {
    throw new Error(mapSupabaseAuthError(res.status, data, "signup"));
  }

  if (!data.access_token) {
    // When email confirmation is enabled, Supabase returns an obfuscated user
    // with empty `identities` for already-registered emails instead of 422.
    const possibleDuplicate =
      Array.isArray(data.user?.identities) && data.user.identities.length === 0;
    return {
      status: "confirmation_required",
      email: data.user?.email || email,
      possibleDuplicate,
      message: possibleDuplicate
        ? "If this email is not already registered, a verification link has been sent. Otherwise, try signing in or resetting your password."
        : "Account created. Please check your email to verify your address before signing in.",
    };
  }

  return {
    status: "authenticated",
    accessToken: data.access_token,
    refreshToken: data.refresh_token ?? null,
    email: data.user?.email || email,
    message: "Account created and signed in.",
  };
}

export async function supabaseRefreshToken(
  cfg: SupabaseAuthConfig,
  refreshToken: string,
  fetchImpl: FetchFn = fetch
): Promise<{ accessToken: string; refreshToken: string | null } | null> {
  const url = cfg.supabaseUrl.trim().replace(/\/+$/, "");
  const key = cfg.supabaseAnonKey.trim();
  if (!url || !key || !refreshToken) return null;

  try {
    const res = await fetchImpl(`${url}/auth/v1/token?grant_type=refresh_token`, {
      method: "POST",
      headers: { "Content-Type": "application/json", apikey: key },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    const data = await safeJson<{
      access_token?: string;
      refresh_token?: string;
    }>(res);
    if (!res.ok || !data.access_token) {
      return null;
    }
    return {
      accessToken: data.access_token,
      refreshToken: data.refresh_token ?? null,
    };
  } catch {
    return null;
  }
}

export async function supabaseRequestPasswordRecovery(
  cfg: SupabaseAuthConfig,
  email: string,
  redirectTo?: string,
  fetchImpl: FetchFn = fetch
): Promise<void> {
  const { url, key } = assertConfigured(cfg);
  const endpoint = redirectTo
    ? `${url}/auth/v1/recover?redirect_to=${encodeURIComponent(redirectTo)}`
    : `${url}/auth/v1/recover`;

  let res: Response;
  try {
    res = await fetchImpl(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json", apikey: key },
      body: JSON.stringify({ email }),
    });
  } catch {
    throw new Error(_DEFAULT_TIMEOUT_ERROR);
  }

  if (!res.ok) {
    const data = await safeJson<SupabaseErrorPayload>(res);
    throw new Error(mapSupabaseAuthError(res.status, data, "recover"));
  }
}

export async function supabaseUpdatePassword(
  cfg: SupabaseAuthConfig,
  accessToken: string,
  newPassword: string,
  fetchImpl: FetchFn = fetch
): Promise<void> {
  const { url, key } = assertConfigured(cfg);
  let res: Response;
  try {
    res = await fetchImpl(`${url}/auth/v1/user`, {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        apikey: key,
        Authorization: `Bearer ${accessToken}`,
      },
      body: JSON.stringify({ password: newPassword }),
    });
  } catch {
    throw new Error(_DEFAULT_TIMEOUT_ERROR);
  }

  if (!res.ok) {
    const data = await safeJson<SupabaseErrorPayload>(res);
    throw new Error(mapSupabaseAuthError(res.status, data, "reset"));
  }
}

export async function supabaseSignOut(
  cfg: SupabaseAuthConfig,
  accessToken: string,
  fetchImpl: FetchFn = fetch
): Promise<void> {
  const url = cfg.supabaseUrl.trim().replace(/\/+$/, "");
  const key = cfg.supabaseAnonKey.trim();
  if (!url || !key || !accessToken) return;

  try {
    await fetchImpl(`${url}/auth/v1/logout`, {
      method: "POST",
      headers: {
        apikey: key,
        Authorization: `Bearer ${accessToken}`,
      },
    });
  } catch {
    // Best-effort remote revoke; local session is always cleared.
  }
}
