"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { ApiError, configureApiClient } from "@/lib/api-client";
import { APP_CONFIG } from "@/lib/config";
import { veriherdApi } from "@/services/veriherd-api";
import type {
  CooperativeMembershipSummary,
  CurrentUserResponse,
  FarmMembershipSummary,
} from "@/types/api";

type FarmRole = FarmMembershipSummary["membership_role"];

const TOKEN_STORAGE_KEY = "veriherd.access_token";
const REFRESH_STORAGE_KEY = "veriherd.refresh_token";
const FARM_STORAGE_KEY = "veriherd.selected_farm_id";

export interface SignUpResult {
  status: "authenticated" | "confirmation_required";
  email: string;
  message: string;
}

interface AuthContextValue {
  isHydrating: boolean;
  isAuthenticated: boolean;
  accessToken: string | null;
  user: CurrentUserResponse | null;
  farmMemberships: FarmMembershipSummary[];
  cooperativeMemberships: CooperativeMembershipSummary[];
  selectedFarmId: string | null;
  selectedFarmMembership: FarmMembershipSummary | null;
  selectedFarmRole: FarmRole | null;
  isPlatformAdmin: boolean;
  authError: string | null;
  supabaseConfigured: boolean;
  signInWithPassword: (email: string, password: string) => Promise<void>;
  signUpWithPassword: (
    fullName: string,
    email: string,
    password: string
  ) => Promise<SignUpResult>;
  signInWithToken: (token: string) => Promise<void>;
  signOut: () => void;
  selectFarm: (farmId: string | null) => void;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [isHydrating, setIsHydrating] = useState(true);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [me, setMe] = useState<CurrentUserResponse | null>(null);
  const [selectedFarmId, setSelectedFarmId] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);

  const tokenRef = useRef<string | null>(null);
  tokenRef.current = accessToken;
  const refreshPromiseRef = useRef<Promise<string | null> | null>(null);

  const clearSession = useCallback((message?: string) => {
    tokenRef.current = null;
    setAccessToken(null);
    setMe(null);
    setSelectedFarmId(null);
    if (message) {
      setAuthError(message);
    }
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
      window.localStorage.removeItem(REFRESH_STORAGE_KEY);
    }
  }, []);

  const hydrateFromToken = useCallback(
    async (
      token: string,
      options?: { allowProvision?: boolean; fullName?: string }
    ) => {
      tokenRef.current = token;
      setAccessToken(token);
      setAuthError(null);
      let profile: CurrentUserResponse;
      try {
        profile = await veriherdApi.auth.me(undefined, { skipRefresh: true });
      } catch (err) {
        if (
          options?.allowProvision &&
          err instanceof ApiError &&
          err.status === 401
        ) {
          profile = await veriherdApi.auth.provision(
            options.fullName ? { full_name: options.fullName } : undefined
          );
        } else {
          throw err;
        }
      }
      setMe(profile);

      const savedFarmId =
        typeof window !== "undefined"
          ? window.localStorage.getItem(FARM_STORAGE_KEY)
          : null;
      const memberships = profile.farm_memberships;
      if (savedFarmId && memberships.some((m) => m.farm_id === savedFarmId)) {
        setSelectedFarmId(savedFarmId);
      } else if (memberships.length > 0) {
        const firstFarmId = memberships[0].farm_id;
        setSelectedFarmId(firstFarmId);
        if (typeof window !== "undefined") {
          window.localStorage.setItem(FARM_STORAGE_KEY, firstFarmId);
        }
      } else {
        setSelectedFarmId(null);
      }
    },
    []
  );

  const tryRefreshSession = useCallback(async (): Promise<string | null> => {
    if (refreshPromiseRef.current) {
      return refreshPromiseRef.current;
    }
    const run = (async (): Promise<string | null> => {
      if (
        typeof window === "undefined" ||
        !APP_CONFIG.supabaseUrl ||
        !APP_CONFIG.supabaseAnonKey
      ) {
        return null;
      }
      const refreshToken = window.localStorage.getItem(REFRESH_STORAGE_KEY);
      if (!refreshToken) return null;
      try {
        const res = await fetch(
          `${APP_CONFIG.supabaseUrl}/auth/v1/token?grant_type=refresh_token`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              apikey: APP_CONFIG.supabaseAnonKey,
            },
            body: JSON.stringify({ refresh_token: refreshToken }),
          }
        );
        const data = (await res.json()) as {
          access_token?: string;
          refresh_token?: string;
        };
        if (!res.ok || !data.access_token) {
          return null;
        }
        tokenRef.current = data.access_token;
        setAccessToken(data.access_token);
        window.localStorage.setItem(TOKEN_STORAGE_KEY, data.access_token);
        if (data.refresh_token) {
          window.localStorage.setItem(REFRESH_STORAGE_KEY, data.refresh_token);
        }
        return data.access_token;
      } catch {
        return null;
      }
    })();
    refreshPromiseRef.current = run;
    try {
      return await run;
    } finally {
      refreshPromiseRef.current = null;
    }
  }, []);

  useEffect(() => {
    configureApiClient({
      getToken: () => tokenRef.current,
      onRefreshToken: tryRefreshSession,
      onUnauthorized: () => {
        clearSession(
          "Your session expired or was revoked. Please sign in again."
        );
      },
    });
  }, [clearSession, tryRefreshSession]);

  useEffect(() => {
    let active = true;
    const bootstrap = async () => {
      if (typeof window === "undefined") {
        if (active) setIsHydrating(false);
        return;
      }
      const savedToken = window.localStorage.getItem(TOKEN_STORAGE_KEY);
      if (!savedToken) {
        if (active) setIsHydrating(false);
        return;
      }
      try {
        await hydrateFromToken(savedToken);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          const refreshedToken = await tryRefreshSession();
          if (refreshedToken) {
            try {
              await hydrateFromToken(refreshedToken);
              if (active) setIsHydrating(false);
              return;
            } catch (retryErr) {
              if (!active) return;
              clearSession(
                retryErr instanceof ApiError
                  ? retryErr.detail
                  : "Unable to verify refreshed session with backend."
              );
              if (active) setIsHydrating(false);
              return;
            }
          }
        }
        const msg =
          err instanceof ApiError
            ? err.detail
            : "Unable to verify saved session with backend.";
        clearSession(msg);
      } finally {
        if (active) setIsHydrating(false);
      }
    };
    void bootstrap();
    return () => {
      active = false;
    };
  }, [clearSession, hydrateFromToken, tryRefreshSession]);

  const signInWithPassword = useCallback(
    async (email: string, password: string) => {
      if (!APP_CONFIG.supabaseUrl || !APP_CONFIG.supabaseAnonKey) {
        throw new Error(
          "Supabase Auth is not configured (NEXT_PUBLIC_SUPABASE_URL / NEXT_PUBLIC_SUPABASE_ANON_KEY)."
        );
      }
      setAuthError(null);
      const res = await fetch(
        `${APP_CONFIG.supabaseUrl}/auth/v1/token?grant_type=password`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            apikey: APP_CONFIG.supabaseAnonKey,
          },
          body: JSON.stringify({ email, password }),
        }
      );
      const data = (await res.json()) as {
        access_token?: string;
        refresh_token?: string;
        error_description?: string;
        msg?: string;
      };
      if (!res.ok || !data.access_token) {
        throw new Error(
          data.error_description || data.msg || "Invalid email or password."
        );
      }
      if (typeof window !== "undefined") {
        window.localStorage.setItem(TOKEN_STORAGE_KEY, data.access_token);
        if (data.refresh_token) {
          window.localStorage.setItem(REFRESH_STORAGE_KEY, data.refresh_token);
        }
      }
      try {
        await hydrateFromToken(data.access_token, { allowProvision: true });
      } catch (err) {
        clearSession();
        throw err;
      }
    },
    [clearSession, hydrateFromToken]
  );

  const signUpWithPassword = useCallback(
    async (
      fullName: string,
      email: string,
      password: string
    ): Promise<SignUpResult> => {
      if (!APP_CONFIG.supabaseUrl || !APP_CONFIG.supabaseAnonKey) {
        throw new Error(
          "Supabase Auth is not configured (NEXT_PUBLIC_SUPABASE_URL / NEXT_PUBLIC_SUPABASE_ANON_KEY)."
        );
      }
      setAuthError(null);
      const res = await fetch(`${APP_CONFIG.supabaseUrl}/auth/v1/signup`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          apikey: APP_CONFIG.supabaseAnonKey,
        },
        body: JSON.stringify({
          email,
          password,
          data: { full_name: fullName },
        }),
      });
      const data = (await res.json().catch(() => ({}))) as {
        access_token?: string;
        refresh_token?: string;
        user?: { email?: string };
        error_description?: string;
        msg?: string;
        message?: string;
        error_code?: string;
      };
      if (!res.ok) {
        const rawMessage =
          data.error_description || data.msg || data.message || "";
        const normalized = rawMessage.toLowerCase();
        if (
          data.error_code === "signup_disabled" ||
          normalized.includes("signups not allowed")
        ) {
          throw new Error(
            "Public account registration is currently disabled."
          );
        }
        if (
          data.error_code === "user_already_exists" ||
          normalized.includes("already registered") ||
          normalized.includes("already exists")
        ) {
          throw new Error(
            "An account with this email already exists. Please sign in instead."
          );
        }
        throw new Error(rawMessage || "Unable to create account.");
      }

      if (!data.access_token) {
        return {
          status: "confirmation_required",
          email: data.user?.email || email,
          message:
            "Account created. Please check your email to verify your address before signing in.",
        };
      }

      if (typeof window !== "undefined") {
        window.localStorage.setItem(TOKEN_STORAGE_KEY, data.access_token);
        if (data.refresh_token) {
          window.localStorage.setItem(REFRESH_STORAGE_KEY, data.refresh_token);
        }
      }

      try {
        await hydrateFromToken(data.access_token, {
          allowProvision: true,
          fullName,
        });
      } catch (err) {
        clearSession();
        throw err;
      }

      return {
        status: "authenticated",
        email: data.user?.email || email,
        message: "Account created and signed in.",
      };
    },
    [clearSession, hydrateFromToken]
  );

  const signInWithToken = useCallback(
    async (token: string) => {
      const cleaned = token.trim();
      if (!cleaned) {
        throw new Error("Bearer token is required.");
      }
      setAuthError(null);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(TOKEN_STORAGE_KEY, cleaned);
      }
      try {
        await hydrateFromToken(cleaned, { allowProvision: true });
      } catch (err) {
        clearSession();
        throw err;
      }
    },
    [clearSession, hydrateFromToken]
  );

  const signOut = useCallback(() => {
    const token = tokenRef.current;
    if (
      token &&
      APP_CONFIG.supabaseUrl &&
      APP_CONFIG.supabaseAnonKey &&
      typeof window !== "undefined"
    ) {
      void fetch(`${APP_CONFIG.supabaseUrl}/auth/v1/logout`, {
        method: "POST",
        headers: {
          apikey: APP_CONFIG.supabaseAnonKey,
          Authorization: `Bearer ${token}`,
        },
      }).catch(() => undefined);
    }
    clearSession();
  }, [clearSession]);

  const selectFarm = useCallback((farmId: string | null) => {
    setSelectedFarmId(farmId);
    if (typeof window !== "undefined") {
      if (farmId) {
        window.localStorage.setItem(FARM_STORAGE_KEY, farmId);
      } else {
        window.localStorage.removeItem(FARM_STORAGE_KEY);
      }
    }
  }, []);

  const refreshMe = useCallback(async () => {
    if (!tokenRef.current) return;
    await hydrateFromToken(tokenRef.current);
  }, [hydrateFromToken]);

  const farmMemberships = useMemo(() => me?.farm_memberships ?? [], [me]);
  const cooperativeMemberships = useMemo(
    () => me?.cooperative_memberships ?? [],
    [me]
  );
  const selectedFarmMembership = useMemo(
    () =>
      farmMemberships.find((m) => m.farm_id === selectedFarmId) ?? null,
    [farmMemberships, selectedFarmId]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      isHydrating,
      isAuthenticated: Boolean(accessToken && me),
      accessToken,
      user: me ?? null,
      farmMemberships,
      cooperativeMemberships,
      selectedFarmId,
      selectedFarmMembership,
      selectedFarmRole: selectedFarmMembership?.membership_role ?? null,
      isPlatformAdmin: me?.platform_role === "platform_admin",
      authError,
      supabaseConfigured: Boolean(
        APP_CONFIG.supabaseUrl && APP_CONFIG.supabaseAnonKey
      ),
      signInWithPassword,
      signUpWithPassword,
      signInWithToken,
      signOut,
      selectFarm,
      refreshMe,
    }),
    [
      accessToken,
      authError,
      cooperativeMemberships,
      farmMemberships,
      isHydrating,
      me,
      refreshMe,
      selectFarm,
      selectedFarmId,
      selectedFarmMembership,
      signInWithPassword,
      signUpWithPassword,
      signInWithToken,
      signOut,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return ctx;
}
