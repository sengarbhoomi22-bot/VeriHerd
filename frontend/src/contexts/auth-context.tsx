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
import { BRAND } from "@/lib/brand";
import { APP_CONFIG } from "@/lib/config";
import {
  supabaseRefreshToken,
  supabaseRequestPasswordRecovery,
  supabaseSignInWithPassword,
  supabaseSignOut,
  supabaseSignUpWithPassword,
  supabaseUpdatePassword,
  type SupabaseAuthConfig,
} from "@/lib/supabase-auth";
import { vatasaraApi } from "@/services/vatasara-api";
import type {
  CooperativeMembershipSummary,
  CurrentUserResponse,
  FarmMembershipSummary,
} from "@/types/api";

type FarmRole = FarmMembershipSummary["membership_role"];

const TOKEN_STORAGE_KEY = `${BRAND.storagePrefix}.access_token`;
const REFRESH_STORAGE_KEY = `${BRAND.storagePrefix}.refresh_token`;
const FARM_STORAGE_KEY = `${BRAND.storagePrefix}.selected_farm_id`;
const LEGACY_TOKEN_STORAGE_KEY = `${BRAND.legacyStoragePrefix}.access_token`;
const LEGACY_REFRESH_STORAGE_KEY = `${BRAND.legacyStoragePrefix}.refresh_token`;
const LEGACY_FARM_STORAGE_KEY = `${BRAND.legacyStoragePrefix}.selected_farm_id`;

function readStorageWithLegacyFallback(key: string, legacyKey: string): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(key) ?? window.localStorage.getItem(legacyKey);
}

export interface SignUpResult {
  status: "authenticated" | "confirmation_required";
  email: string;
  message: string;
  possibleDuplicate?: boolean;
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
  isDemoMode: boolean;
  demoConfigured: boolean;
  authError: string | null;
  supabaseConfigured: boolean;
  signInWithPassword: (email: string, password: string) => Promise<void>;
  signInAsDemo: () => Promise<void>;
  signUpWithPassword: (
    fullName: string,
    email: string,
    password: string
  ) => Promise<SignUpResult>;
  signInWithToken: (token: string, refreshToken?: string | null) => Promise<void>;
  requestPasswordReset: (email: string) => Promise<void>;
  completePasswordReset: (accessToken: string, newPassword: string) => Promise<void>;
  signOut: () => void;
  selectFarm: (farmId: string | null) => void;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const SUPABASE_CONFIG: SupabaseAuthConfig = {
  supabaseUrl: APP_CONFIG.supabaseUrl,
  supabaseAnonKey: APP_CONFIG.supabaseAnonKey,
};

function getAuthRedirectUrl(): string | undefined {
  if (typeof window === "undefined") return undefined;
  return `${window.location.origin}/login`;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [isHydrating, setIsHydrating] = useState(true);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [me, setMe] = useState<CurrentUserResponse | null>(null);
  const [selectedFarmId, setSelectedFarmId] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);

  const tokenRef = useRef<string | null>(null);
  tokenRef.current = accessToken;
  const refreshPromiseRef = useRef<Promise<string | null> | null>(null);
  // Guards against duplicate concurrent interactive auth actions.
  const actionInFlightRef = useRef(false);
  // Monotonic counter preventing an in-flight refresh from resurrecting a signed-out session.
  const sessionGenerationRef = useRef(0);

  const clearSession = useCallback((message?: string) => {
    sessionGenerationRef.current += 1;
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
      window.localStorage.removeItem(LEGACY_TOKEN_STORAGE_KEY);
      window.localStorage.removeItem(LEGACY_REFRESH_STORAGE_KEY);
    }
  }, []);

  const persistTokens = useCallback(
    (token: string, refreshToken: string | null | undefined) => {
      if (typeof window === "undefined") return;
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
      if (refreshToken) {
        window.localStorage.setItem(REFRESH_STORAGE_KEY, refreshToken);
      } else {
        // Never keep a stale refresh token belonging to a previous account.
        window.localStorage.removeItem(REFRESH_STORAGE_KEY);
      }
    },
    []
  );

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
        profile = await vatasaraApi.auth.me(undefined, { skipRefresh: true });
      } catch (err) {
        if (
          options?.allowProvision &&
          err instanceof ApiError &&
          err.status === 401
        ) {
          profile = await vatasaraApi.auth.provision(
            options.fullName ? { full_name: options.fullName } : undefined
          );
        } else {
          throw err;
        }
      }
      setMe(profile);

      const savedFarmId = readStorageWithLegacyFallback(
        FARM_STORAGE_KEY,
        LEGACY_FARM_STORAGE_KEY
      );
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
    const startGen = sessionGenerationRef.current;
    const run = (async (): Promise<string | null> => {
      if (typeof window === "undefined") return null;
      const refreshToken = readStorageWithLegacyFallback(
        REFRESH_STORAGE_KEY,
        LEGACY_REFRESH_STORAGE_KEY
      );
      if (!refreshToken) return null;
      const refreshed = await supabaseRefreshToken(SUPABASE_CONFIG, refreshToken);
      if (!refreshed) return null;
      // Abort if user signed out or cleared session while refresh was in flight.
      if (sessionGenerationRef.current !== startGen) {
        return null;
      }
      tokenRef.current = refreshed.accessToken;
      setAccessToken(refreshed.accessToken);
      persistTokens(
        refreshed.accessToken,
        refreshed.refreshToken ?? refreshToken
      );
      return refreshed.accessToken;
    })();
    refreshPromiseRef.current = run;
    try {
      return await run;
    } finally {
      refreshPromiseRef.current = null;
    }
  }, [persistTokens]);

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
      const savedToken = readStorageWithLegacyFallback(
        TOKEN_STORAGE_KEY,
        LEGACY_TOKEN_STORAGE_KEY
      );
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
          if (refreshedToken && active) {
            try {
              await hydrateFromToken(refreshedToken);
              return;
            } catch (retryErr) {
              if (!active) return;
              const isUnprovisioned =
                retryErr instanceof ApiError && retryErr.status === 401;
              clearSession(
                isUnprovisioned
                  ? "Your account session is valid, but setup is incomplete or inactive. Please sign in again."
                  : retryErr instanceof ApiError
                    ? retryErr.detail
                    : "Unable to verify refreshed session with backend."
              );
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
      if (actionInFlightRef.current) {
        throw new Error("An authentication request is already in progress.");
      }
      actionInFlightRef.current = true;
      try {
        setAuthError(null);
        const session = await supabaseSignInWithPassword(
          SUPABASE_CONFIG,
          email,
          password
        );
        persistTokens(session.accessToken, session.refreshToken);
        try {
          await hydrateFromToken(session.accessToken, { allowProvision: true });
        } catch (err) {
          clearSession();
          throw err;
        }
      } finally {
        actionInFlightRef.current = false;
      }
    },
    [clearSession, hydrateFromToken, persistTokens]
  );

  const signInAsDemo = useCallback(async () => {
    if (!APP_CONFIG.demoEmail || !APP_CONFIG.demoPassword) {
      throw new Error(
        "Demo mode is not configured (NEXT_PUBLIC_DEMO_EMAIL / NEXT_PUBLIC_DEMO_PASSWORD)."
      );
    }
    await signInWithPassword(APP_CONFIG.demoEmail, APP_CONFIG.demoPassword);
  }, [signInWithPassword]);

  const signUpWithPassword = useCallback(
    async (
      fullName: string,
      email: string,
      password: string
    ): Promise<SignUpResult> => {
      if (actionInFlightRef.current) {
        throw new Error("An authentication request is already in progress.");
      }
      actionInFlightRef.current = true;
      try {
        setAuthError(null);
        const outcome = await supabaseSignUpWithPassword(
          SUPABASE_CONFIG,
          fullName,
          email,
          password,
          getAuthRedirectUrl()
        );
        if (outcome.status === "confirmation_required") {
          return {
            status: "confirmation_required",
            email: outcome.email,
            message: outcome.message,
            possibleDuplicate: outcome.possibleDuplicate,
          };
        }

        persistTokens(outcome.accessToken, outcome.refreshToken);
        try {
          await hydrateFromToken(outcome.accessToken, {
            allowProvision: true,
            fullName,
          });
        } catch (err) {
          clearSession();
          throw err;
        }

        return {
          status: "authenticated",
          email: outcome.email,
          message: outcome.message,
        };
      } finally {
        actionInFlightRef.current = false;
      }
    },
    [clearSession, hydrateFromToken, persistTokens]
  );

  const signInWithToken = useCallback(
    async (token: string, refreshToken?: string | null) => {
      const cleaned = token.trim();
      if (!cleaned) {
        throw new Error("Bearer token is required.");
      }
      if (actionInFlightRef.current) {
        throw new Error("An authentication request is already in progress.");
      }
      actionInFlightRef.current = true;
      try {
        setAuthError(null);
        persistTokens(cleaned, refreshToken ?? null);
        try {
          await hydrateFromToken(cleaned, { allowProvision: true });
        } catch (err) {
          clearSession();
          throw err;
        }
      } finally {
        actionInFlightRef.current = false;
      }
    },
    [clearSession, hydrateFromToken, persistTokens]
  );

  const requestPasswordReset = useCallback(async (email: string) => {
    setAuthError(null);
    await supabaseRequestPasswordRecovery(
      SUPABASE_CONFIG,
      email,
      getAuthRedirectUrl()
    );
  }, []);

  const completePasswordReset = useCallback(
    async (recoveryAccessToken: string, newPassword: string) => {
      setAuthError(null);
      await supabaseUpdatePassword(
        SUPABASE_CONFIG,
        recoveryAccessToken,
        newPassword
      );
      clearSession();
    },
    [clearSession]
  );

  const signOut = useCallback(() => {
    const token = tokenRef.current;
    clearSession();
    if (typeof window !== "undefined") {
      // Clear cached farm/Smart Shed selections so demo state never leaks to the next user.
      window.localStorage.removeItem(FARM_STORAGE_KEY);
      window.localStorage.removeItem(LEGACY_FARM_STORAGE_KEY);
      for (const key of Object.keys(window.sessionStorage)) {
        if (
          key.startsWith(`${BRAND.storagePrefix}.smart_shed.last_job.`) ||
          key.startsWith(`${BRAND.legacyStoragePrefix}.smart_shed.last_job.`)
        ) {
          window.sessionStorage.removeItem(key);
        }
      }
      if (token) {
        void supabaseSignOut(SUPABASE_CONFIG, token);
      }
    }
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
      isDemoMode: Boolean(me?.is_demo),
      demoConfigured: Boolean(
        APP_CONFIG.supabaseUrl &&
          APP_CONFIG.supabaseAnonKey &&
          APP_CONFIG.demoEmail &&
          APP_CONFIG.demoPassword
      ),
      authError,
      supabaseConfigured: Boolean(
        APP_CONFIG.supabaseUrl && APP_CONFIG.supabaseAnonKey
      ),
      signInWithPassword,
      signInAsDemo,
      signUpWithPassword,
      signInWithToken,
      requestPasswordReset,
      completePasswordReset,
      signOut,
      selectFarm,
      refreshMe,
    }),
    [
      accessToken,
      authError,
      completePasswordReset,
      cooperativeMemberships,
      farmMemberships,
      isHydrating,
      me,
      refreshMe,
      requestPasswordReset,
      selectFarm,
      selectedFarmId,
      selectedFarmMembership,
      signInAsDemo,
      signInWithPassword,
      signInWithToken,
      signOut,
      signUpWithPassword,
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
