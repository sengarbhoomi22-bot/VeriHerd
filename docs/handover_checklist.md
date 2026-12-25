# VeriHerd Final Handover Checklist

> **Prepared:** 2026-12-25 | **Scope:** Post-merge inspection, idempotent provisioning, onboarding UX, auth/RBAC audit, Smart Shed recovery, and documentation sync.

---

## 1. Current Verified State
- **Git merge state:** Clean (0 conflict markers, 0 unmerged paths).
- **Backend OpenAPI:** `86` unique paths, `111` operations, `144` schemas (including new `POST /api/v1/auth/provision`).
- **Alembic chain:** Linear `0001` → `0012_m10_idempotency_keys (head)`; `32` SQLAlchemy tables match `32` Alembic `create_table` definitions.
- **Identity & Onboarding:**
  - `POST /api/v1/auth/provision` idempotently provisions verified ES256 Supabase users as `platform_role="standard"` with zero memberships, `AuditLog` tracking, `401` fail-closed on inactive users, `409` on cross-identity email collision, and `422` on spoofed extra fields.
  - `GET /api/v1/auth/me` remains read-only and rejects unregistered/inactive users with `401`.
  - First-farm onboarding policy documented in [onboarding_policy.md](file:///X:/Projects/VeriHerd/docs/onboarding_policy.md); zero-farm `/dashboard` view shows copyable `User ID` + explicit "Register First Farm" CTA to `/settings`.
- **Smart Shed recovery:**
  - `SmartShedJobManager.recover_interrupted_jobs()` runs at default singleton startup to transition orphaned `pending`/`processing` jobs to `failed` with a clear restart message.
  - `SmartShedJobManager.run_job()` sanitizes `ModelLoadError`, `StorageError`, `VideoProcessingError`, `InvalidZoneConfigError`, and unexpected exceptions so internal paths/stack details are never exposed in `job.error_message`.
  - Frontend Smart Shed polling stops cleanly on `401`/`403`/`404` and clears `videoUrl`/track state on farm switch or failure.
- **Frontend–backend alignment:** All active routes match backend `(method, path)`, query params, and Pydantic schemas with zero mock data imports.

---

## 2. Live-Environment Actions Required Before Launch
1. **Fix `backend/.env`:**
   - Change `DATABASE_URL` scheme from `postgresql://` to `postgresql+psycopg://` and append `?sslmode=require` for Supabase Postgres.
   - Leave `SUPABASE_JWKS_URL=""` (empty) so it auto-derives `/auth/v1/.well-known/jwks.json`, or set the full JWKS path explicitly.
   - Populate `SUPABASE_SERVICE_ROLE_KEY` and `SUPABASE_STORAGE_BUCKET` for private media signed URLs (and `SUPABASE_ANON_KEY` for `/api/v1/health` status).
   - Confirm Supabase project uses **ES256** asymmetric JWT signing keys.
2. **Verify `frontend/.env.local`:**
   - Ensure `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_ANON_KEY` match the target backend and Supabase project.
   - Scrub the real-looking Supabase URL/key from `frontend/.env.example` before pushing publicly.
3. **Run DB migrations & live Postgres tests (use a disposable DB for `TEST_DATABASE_URL`):**
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m alembic upgrade head
   $env:TEST_DATABASE_URL = "postgresql+psycopg://USER:PASS@HOST:5432/DISPOSABLE_DB"
   .\.venv\Scripts\python.exe -m pytest -v tests/test_idempotency_postgres.py tests/test_idempotency_http_postgres.py
   ```
4. **Optional Smart Shed CV/ML runtime:**
   - Only when enabling `SMART_SHED_ENABLED=true`, install `backend/requirements-smart-shed.txt` (requires `opencv-python`, `numpy`, `torch`, `ultralytics`).
   - Run the 5 CV-dependent test files (`test_posture_classifier.py`, `test_smart_shed_behavior.py`, `test_smart_shed_pipeline.py`, `test_smart_shed_security.py`, `test_smart_shed_video.py`) once ML deps are installed.

---

## 3. Known Limitations & Cleanup Backlog
- **Prototype Smart Shed persistence:** Local filesystem JSON + in-process `BackgroundTasks` (not PostgreSQL/queue-backed). Temporary ByteTrack IDs are never linked to `Animal.id`. `FEEDING`/`DRINKING` and reproductive CV remain disabled/unavailable.
- **18 unused legacy frontend files:** Left intact on disk per preservation policy (`src/data/mock-data.ts`, `src/hooks/use-veriherd-store.tsx`, `src/lib/services/api.ts`, `src/types/index.ts`, plus unused dialog/chart/shared/ui files). Remove in a dedicated cleanup PR when ready.
- **Token refresh retry:** `auth-context.tsx` refreshes expired JWTs asynchronously on `401`, so the first failed request rejects while subsequent requests succeed.
- **Self-service invites:** Joining an existing farm currently uses manual `User ID` sharing (`POST /api/v1/farms/{farm_id}/memberships`). No email invite-token table exists yet.
- **Minor tooling:** `*.tsbuildinfo` has been added to `.gitignore`; `npm ci` reported 3 audit vulnerabilities (`1 moderate, 2 high` — all require major breaking upgrades: `next@16` for bundled `postcss`, `zod@4` which is only imported by 3 unused legacy mock dialogs).

---

## 4. Manual Live Supabase Signup → Provision → `/auth/me` → First-Farm Verification Steps
*(Run only against a non-production dev/staging database and Supabase project with ES256 signing keys enabled.)*

1. **Apply migrations (after confirming `backend/.env` uses `postgresql+psycopg://...?sslmode=require` and `SUPABASE_JWKS_URL=""`):**
   - `cd backend; .\.venv\Scripts\python.exe -m alembic upgrade head`
   - Confirm `.\.venv\Scripts\python.exe -m alembic current` reports `0012_m10_idempotency_keys (head)`.
2. **Start backend and verify probes:**
   - `cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`
   - `curl.exe http://127.0.0.1:8000/api/v1/health` → `status: "ok"`, `database_configured: true`, `supabase_configured: true`
   - `curl.exe http://127.0.0.1:8000/api/v1/ready` → `status: "ready"`, `database: "ok"`
3. **Start frontend (`frontend/.env.local` configured):**
   - `cd frontend; npm run dev`
4. **Test signup & idempotent provisioning:**
   - Open `http://localhost:3000/login` → **Create Account** with a test email.
   - If email confirmation is enabled, verify the email link and return to **Sign In**.
   - On first authenticated sign-in, confirm in browser DevTools Network tab:
     1. `GET /api/v1/auth/me` returns `401` (unregistered user).
     2. `POST /api/v1/auth/provision` returns `201 Created` with `platform_role: "standard"`, `farm_memberships: []`, `cooperative_memberships: []`.
     3. Refresh page → `GET /api/v1/auth/me` returns `200 OK` (no re-provision).
     4. Calling `POST /api/v1/auth/provision` again with the same JWT returns `200 OK` with the identical `id` and does not duplicate rows in `users` or `audit_logs`.
5. **Test first-farm onboarding:**
   - On `/dashboard`, confirm the zero-farm onboarding card shows your copyable `User ID` and **Register First Farm** button.
   - Click **Register First Farm** → `/settings` → create an independent farm (`cooperative_id` omitted).
   - Confirm `POST /api/v1/farms` returns `201 Created`, `/auth/me` now lists that farm with `membership_role: "owner"`, and `/dashboard` loads that farm's data cleanly.
6. **Test negative / isolation guards:**
   - Confirm a second freshly signed-up user gets `404` when requesting the first user's `farm_id` via `GET /api/v1/farms/{farm_id}` and cannot create a `veterinarian`/`inspector` membership (`403` for farm owner, `404` for non-member).
7. **Test `401` silent refresh retry:**
   - After an access token expires (or is revoked in Supabase), trigger any API action and confirm `/auth/v1/token?grant_type=refresh_token` runs once and the original request replays cleanly and returns `200`.
