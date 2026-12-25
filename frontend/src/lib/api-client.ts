import { APP_CONFIG } from "@/lib/config";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  readonly fieldErrors?: Array<{ loc: string; msg: string }>;

  constructor(
    status: number,
    detail: string,
    fieldErrors?: Array<{ loc: string; msg: string }>
  ) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.fieldErrors = fieldErrors;
  }
}

type TokenProvider = () => string | null;
type RefreshTokenHandler = () => Promise<string | null>;
type UnauthorizedHandler = () => void;

let _getToken: TokenProvider = () => null;
let _onRefreshToken: RefreshTokenHandler | null = null;
let _onUnauthorized: UnauthorizedHandler | null = null;

export function configureApiClient(opts: {
  getToken: TokenProvider;
  onRefreshToken?: RefreshTokenHandler;
  onUnauthorized?: UnauthorizedHandler;
}): void {
  _getToken = opts.getToken;
  _onRefreshToken = opts.onRefreshToken ?? null;
  _onUnauthorized = opts.onUnauthorized ?? null;
}

function makeRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `vh-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

function normalizeErrorDetail(status: number, payload: unknown): {
  detail: string;
  fieldErrors?: Array<{ loc: string; msg: string }>;
} {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const rawDetail = (payload as { detail: unknown }).detail;
    if (typeof rawDetail === "string" && rawDetail.trim()) {
      return { detail: rawDetail };
    }
    if (Array.isArray(rawDetail)) {
      const fieldErrors = rawDetail
        .filter((item): item is { loc?: unknown; msg?: unknown } => Boolean(item && typeof item === "object"))
        .map((item) => ({
          loc: Array.isArray(item.loc) ? item.loc.map(String).join(".") : "input",
          msg: typeof item.msg === "string" ? item.msg : "Invalid value",
        }));
      const summary = fieldErrors.map((e) => `${e.loc}: ${e.msg}`).join("; ");
      return {
        detail: summary || "Validation failed. Please check your input.",
        fieldErrors,
      };
    }
  }

  switch (status) {
    case 400:
      return { detail: "Invalid request parameters." };
    case 401:
      return { detail: "Authentication required or session expired." };
    case 403:
      return { detail: "You do not have permission for this action." };
    case 404:
      return { detail: "Requested resource was not found or is inaccessible." };
    case 409:
      return { detail: "Action conflicts with current record state." };
    case 422:
      return { detail: "Validation failed. Please verify the entered values." };
    case 429:
      return { detail: "Too many requests. Please try again shortly." };
    case 502:
    case 503:
      return { detail: "Service is temporarily unavailable." };
    default:
      return { detail: "Unexpected server error occurred." };
  }
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  query?: Record<string, string | number | boolean | null | undefined>;
  body?: unknown;
  formData?: FormData;
  headers?: Record<string, string>;
  idempotencyKey?: string;
  signal?: AbortSignal;
  skipAuth?: boolean;
  skipRefresh?: boolean;
  responseType?: "json" | "blob";
}

export function buildApiUrl(
  path: string,
  query?: Record<string, string | number | boolean | null | undefined>
): string {
  const cleanPath = path.startsWith("/") ? path : `/${path}`;
  const url = new URL(`${APP_CONFIG.apiBaseUrl}${cleanPath}`);
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== "") {
        url.searchParams.set(k, String(v));
      }
    }
  }
  return url.toString();
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  return executeApiRequest<T>(path, options, false);
}

async function executeApiRequest<T>(
  path: string,
  options: RequestOptions,
  retried: boolean,
  overrideToken?: string,
  existingRequestId?: string
): Promise<T> {
  const {
    method = "GET",
    query,
    body,
    formData,
    headers = {},
    idempotencyKey,
    signal,
    skipAuth = false,
    skipRefresh = false,
    responseType = "json",
  } = options;

  const reqHeaders = new Headers(headers);
  const requestId = existingRequestId ?? makeRequestId();
  reqHeaders.set("X-Request-ID", requestId);

  if (!skipAuth) {
    const token = overrideToken ?? _getToken();
    if (token) {
      reqHeaders.set("Authorization", `Bearer ${token}`);
    }
  }

  if (idempotencyKey) {
    reqHeaders.set("Idempotency-Key", idempotencyKey);
  }

  let fetchBody: BodyInit | undefined;
  if (formData) {
    fetchBody = formData;
  } else if (body !== undefined) {
    reqHeaders.set("Content-Type", "application/json");
    fetchBody = JSON.stringify(body);
  }

  let res: Response;
  try {
    res = await fetch(buildApiUrl(path, query), {
      method,
      headers: reqHeaders,
      body: fetchBody,
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiError(503, "Unable to reach the VeriHerd backend API.");
  }

  if (!res.ok) {
    let payload: unknown = null;
    try {
      payload = await res.json();
    } catch {
      payload = null;
    }
    if (res.status === 401 && !skipAuth && !skipRefresh) {
      if (!retried && _onRefreshToken) {
        const refreshedToken = await _onRefreshToken();
        if (refreshedToken) {
          return executeApiRequest<T>(
            path,
            options,
            true,
            refreshedToken,
            requestId
          );
        }
      }
      if (_onUnauthorized) {
        _onUnauthorized();
      }
    }
    const normalized = normalizeErrorDetail(res.status, payload);
    throw new ApiError(res.status, normalized.detail, normalized.fieldErrors);
  }

  if (responseType === "blob") {
    return (await res.blob()) as T;
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export function generateIdempotencyKey(prefix = "vh"): string {
  return `${prefix}-${makeRequestId()}`;
}
