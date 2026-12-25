# VeriHerd Local & Staging Runtime Setup Guide

> **Never commit `backend/.env`, `frontend/.env.local`, service-role keys, or database passwords.**

---

## 1. Required Environment Variables

### Backend (`backend/.env`, template: `backend/.env.example`)

| Variable | Visibility | Purpose / Default |
|---|---|---|
| `DATABASE_URL` | **Server-only** | PostgreSQL connection string (`postgresql+psycopg://<USER>:<PASSWORD>@<HOST>:<PORT>/<DB_NAME>`). |
| `TEST_DATABASE_URL` | **Server-only** | Dedicated PostgreSQL DB for running the 15 live PostgreSQL idempotency tests. |
| `SUPABASE_URL` | Server & Public | Base HTTPS URL of your Supabase project (`https://<PROJECT_REF>.supabase.co`). |
| `SUPABASE_ANON_KEY` | Public-safe | Supabase anon key (optional on backend). |
| `SUPABASE_SERVICE_ROLE_KEY` | **Server-only (SECRET)** | Used strictly server-side by `app/services/media.py` for private Storage signed URLs & object deletion. **Never** expose to frontend. |
| `SUPABASE_JWT_AUDIENCE` | Server | Expected JWT `aud` claim (default: `"authenticated"`). |
| `SUPABASE_JWT_ALGORITHMS` | Server | Enforced `"ES256"` only (no HS256 fallback). |
| `SUPABASE_JWT_ISSUER` / `SUPABASE_JWKS_URL` | Server | Optional overrides; derived from `SUPABASE_URL` when blank. |
| `SUPABASE_STORAGE_BUCKET` | Server | Private Supabase Storage bucket name (fallback: `"veriherd-private-metadata"`). |
| `ALLOWED_ORIGINS` | Server | CORS origins (`http://localhost:3000,http://127.0.0.1:3000`). |
| `DEBUG` | Server | Must remain `false` in production. |
| `SMART_SHED_ENABLED` | Server | Default `false` (`503` on upload/process when disabled). |

### Frontend (`frontend/.env.local`, template: `frontend/.env.example`)

| Variable | Visibility | Purpose / Default |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | **Public (browser)** | FastAPI base URL (default: `http://127.0.0.1:8000/api/v1`). |
| `NEXT_PUBLIC_SUPABASE_URL` | **Public (browser)** | Supabase project HTTPS URL for `/auth/v1/token` sign-in & refresh. |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | **Public (browser)** | Supabase anon key for GoTrue REST auth requests. |

---

## 2. Local PostgreSQL Setup & Alembic Migrations

1. Provision a PostgreSQL 13+ instance (required for core `gen_random_uuid()` used across migrations `0001`–`0012`).
2. Create an application database (and optionally a separate test database for `TEST_DATABASE_URL`).
3. Copy `backend/.env.example` to `backend/.env` and set `DATABASE_URL`.
4. Run migrations from `backend/`:
   ```powershell
   cd D:\VeriHerd\backend
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```
   Expected head: `0012_m10_idempotency_keys (head)`.

---

## 3. Supabase Project & Storage Setup

1. **Authentication (ES256):** Enable asymmetric **ES256** (`EC P-256`) JWT signing keys in Supabase Auth so `${SUPABASE_URL}/auth/v1/.well-known/jwks.json` publishes the P-256 public key.
2. **User Provisioning:** Ensure authenticated Supabase users (`sub`) have matching active rows in PostgreSQL `users` (`auth_subject = <sub>`) and `farm_memberships`.
3. **Private Storage Bucket:** Create a **private** bucket (not public) matching `SUPABASE_STORAGE_BUCKET` (e.g. `veriherd-private-metadata`). Set `SUPABASE_SERVICE_ROLE_KEY` in `backend/.env` only.

---

## 4. Startup & Health-Check Commands

### Start Backend
```powershell
cd D:\VeriHerd\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Verify Health & Readiness
```powershell
curl.exe http://127.0.0.1:8000/api/v1/health
curl.exe http://127.0.0.1:8000/api/v1/ready
```
- `/api/v1/health` returns `200` (`{"status":"ok"}`) without DB access.
- `/api/v1/ready` runs `SELECT 1` against PostgreSQL (`200` when connected, `503` otherwise).

### Start Frontend
```powershell
cd D:\VeriHerd\frontend
npm.cmd run dev
```
Open `http://localhost:3000` (redirects to `/login` when unauthenticated).
