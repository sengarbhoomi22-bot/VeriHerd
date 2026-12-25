# Vatasara Stage 5A: Runtime Readiness Audit

> **Branch:** `integration/phase-1-backend` | **Date:** 2026-12-24

---

## 1. Authentication & Session Lifecycle Audit (`frontend/src/contexts/auth-context.tsx`)

- **SDK Conflict Check:** `@supabase/supabase-js` is **not** installed in `frontend/package.json`. `AuthProvider` calls Supabase GoTrue REST endpoints directly (`/auth/v1/token?grant_type=password`, `grant_type=refresh_token`, `/auth/v1/logout`), so there is zero SDK conflict.
- **Session Restoration & Refresh:** `bootstrap` restores `vatasara.access_token` (with legacy fallback from `veriherd.access_token`), validates via `GET /api/v1/auth/me`, and on `401` performs a single-flight `tryRefreshSession()` (`refreshPromiseRef`) before clearing `localStorage` and `tokenRef`.
- **Note for Live Testing:** Because `apiRequest` invokes `onUnauthorized` asynchronously without re-sending the failed request, the first request after an access token expires rejects with `401` while `tryRefreshSession()` refreshes the token for subsequent requests.
- **Secret Isolation:** `SUPABASE_SERVICE_ROLE_KEY` is absent from all `frontend/` files.

---

## 2. Readiness Classification Matrix

| Requirement | Status | Source / Evidence |
|---|---|---|
| **Backend App Startup & Health (`GET /api/v1/health`)** | **Verified** | `test_health.py` (`9 passed`), `app.main` imports cleanly. |
| **Frontend Build, TypeScript & ESLint** | **Verified** | `tsc --noEmit` (`0` errors), `next lint` (`0` warnings/errors), `next build` (`16/16` pages). |
| **Alembic Migration Chain (`0001`–`0012`)** | **Verified (Static)** | `alembic heads` = `0012_m10_idempotency_keys`; uses core `gen_random_uuid()` (PG 13+) and `VARCHAR(64)` `alembic_version`. |
| **Backend Unit & Mocked API Suite (`231 passed`)** | **Verified** | `pytest -v` (`231 passed, 15 skipped`). |
| **PostgreSQL Connection (`DATABASE_URL`, `TEST_DATABASE_URL`)** | **Requires configuration** | `backend/.env` does not exist; `psql`/`pg_isready` absent; Docker daemon not running. |
| **Live `alembic upgrade head` & 15 PG Idempotency Tests** | **Not verified** | Skipped (`15 skipped`) without `TEST_DATABASE_URL`. |
| **Supabase Project (`SUPABASE_URL`, ES256 JWKS, `SUPABASE_ANON_KEY`)** | **Requires external credentials** | `SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_ANON_KEY` unset. |
| **Supabase Private Storage Bucket & `SUPABASE_SERVICE_ROLE_KEY`** | **Requires external credentials** | Bucket & service-role key unset; signed URL endpoints verified via unit mocks (`test_media_storage_api.py`). |
| **Live Browser-to-Backend E2E Flows** | **Not verified** | Blocked until PostgreSQL and Supabase credentials are configured. |

---

## 3. Exact Local Startup & Connectivity Verification Commands

1. **Apply DB migrations (after setting `DATABASE_URL` in `backend/.env`):**
   `cd D:\VeriHerd\backend; .\.venv\Scripts\python.exe -m alembic upgrade head`
2. **Run live PostgreSQL idempotency tests (after setting `TEST_DATABASE_URL`):**
   `cd D:\VeriHerd\backend; .\.venv\Scripts\python.exe -m pytest -v tests/test_idempotency_http_postgres.py tests/test_idempotency_postgres.py`
3. **Start backend & check readiness:**
   `cd D:\VeriHerd\backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`
   `curl.exe http://127.0.0.1:8000/api/v1/health; curl.exe http://127.0.0.1:8000/api/v1/ready`
4. **Start frontend (after setting `frontend/.env.local`):**
   `cd D:\VeriHerd\frontend; npm.cmd run dev`
