# VeriHerd Backend

FastAPI backend for **VeriHerd – ReproCare 360** — ethical dairy welfare tracking,
reproductive records, recovery management, welfare intelligence, digital
passports, cooperative traceability, calf adoption and grounded AI summaries.

## Stack

- **Python 3.11+** (tested with Python 3.12)
- **FastAPI** + **Uvicorn**
- **Pydantic v2** + **Pydantic Settings**
- **SQLAlchemy 2.x** + **PostgreSQL** (`psycopg[binary]`)
- **Alembic** (database migrations)
- **Supabase Auth** (ES256 JWT verification via JWKS — no Supabase client library required at runtime)
- **Pytest** + **HTTPX** (testing)

## Prerequisites

- Python **3.11 or newer**
- A **PostgreSQL** database (local or hosted; Supabase Postgres works)
- A **Supabase project** for authentication. JWT verification uses the project's
  public JWKS endpoint (`https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json`)
  — no secret key is needed for token verification.
- No other external services, API keys, or paid dependencies are required for
  the Phase 1 backend.

## Local setup

From the `backend/` directory:

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
```

### Installing dependencies

Runtime dependencies only:

```bash
pip install -r requirements.txt
```

Development/test dependencies (runtime + pytest/httpx):

```bash
pip install -r requirements-dev.txt
```

### Reproducible (locked) installation

`requirements-lock.txt` pins every runtime **and** development dependency —
including all transitive dependencies — to exact versions with SHA-256 hashes.
It is generated for Python 3.11 and is the recommended installation path for
CI and deployments:

```bash
pip install -r requirements-lock.txt
```

To regenerate the lock after changing `requirements.txt` / `requirements-dev.txt`
(requires [`uv`](https://docs.astral.sh/uv/)):

```bash
uv pip compile requirements-dev.txt -o requirements-lock.txt --generate-hashes --python-version 3.11
```

### Environment configuration

Copy the template and fill in real values locally — **never commit `.env` or
real credentials**:

```bash
cp .env.example .env
```

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy PostgreSQL DSN, e.g. `postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME`. Required for migrations and all database-backed routes. |
| `SUPABASE_URL` | Supabase project URL (`https://<ref>.supabase.co`). Used to derive JWT issuer and JWKS URL. |
| `SUPABASE_JWT_ISSUER` | Optional `iss` override; defaults to `<SUPABASE_URL>/auth/v1`. |
| `SUPABASE_JWKS_URL` | Optional JWKS URL override; defaults to `<SUPABASE_URL>/auth/v1/.well-known/jwks.json`. Must be HTTPS. |
| `SUPABASE_JWT_AUDIENCE` | Expected `aud` claim (default `authenticated`). |
| `SUPABASE_JWT_ALGORITHMS` | Strictly `ES256` — any other value fails configuration validation. |
| `JWT_LEEWAY_SECONDS` | Clock-skew tolerance (default 10). |
| `JWT_JWKS_CACHE_SECONDS` / `JWT_JWKS_TIMEOUT_SECONDS` | JWKS cache TTL (default 300) and fetch timeout (default 5s). |
| `SUPABASE_ANON_KEY` / `SUPABASE_SERVICE_ROLE_KEY` / `SUPABASE_STORAGE_BUCKET` | Declared for planned storage features; **unused by Phase 1 code paths**. |
| `ALLOWED_ORIGINS` | CORS allowlist (JSON array or comma-separated). Never use `*` with credentials in production. |
| `ENVIRONMENT` | Deployment environment label (`development`, `staging`, `production`). |
| `DEBUG` | FastAPI debug mode. **Defaults to `false`** — set `true` only for local development. |
| `APP_NAME`, `APP_VERSION`, `API_V1_PREFIX` | Service metadata and route prefix (defaults shown in `.env.example`). |

In production, inject secrets through the platform's secret manager rather than
committing `.env` files.

## Database migrations

All Alembic commands run from the `backend/` directory and read `DATABASE_URL`
from the environment / `.env` automatically — no credentials are stored in
`alembic.ini`.

```bash
# Apply all pending migrations to head (revision 0012)
alembic upgrade head

# Show current revision
alembic current

# Show migration heads (must report exactly one: 0012_m10_idempotency_keys)
alembic heads

# Show revision history
alembic history
```

**Apply migrations against the intended database before deploying new code.**

The migration history is a single linear chain `0001 → 0012`. `alembic/env.py`
contains a compatibility repair: revisions `0006`–`0009` have IDs longer than
Alembic's default `VARCHAR(32)` version column, so the environment registers a
PostgreSQL implementation whose `alembic_version.version_num` column is
`VARCHAR(64)` and idempotently widens any pre-existing narrower column before
migrating. Historical migration files are unchanged.

### Downgrades — read before running

```bash
alembic downgrade -1   # one revision
alembic downgrade base # everything
```

**Downgrades can permanently delete data. Never run them casually against a
production database.** Always take a backup first and prefer forward-fix
migrations for production incidents.

## Running the API

Local development (auto-reload):

```bash
uvicorn app.main:app --reload --port 8000
```

Production (no `--reload`; run behind a process manager / ASGI server such as
Uvicorn with multiple workers or a platform-managed runner):

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Set `ENVIRONMENT=production` and keep `DEBUG=false` for production deployments.

- Liveness (process up, no DB check): `GET /api/v1/health`
- Readiness (verifies PostgreSQL connectivity): `GET /api/v1/ready`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- OpenAPI schema: `http://127.0.0.1:8000/api/v1/openapi.json`

> The application starts and `/api/v1/health` responds even without
> `DATABASE_URL` or Supabase credentials; `/api/v1/ready` reports `503` until
> the database is reachable.

## Running tests

From `backend/` with dev dependencies installed:

```bash
# Full suite (PostgreSQL integration tests skip without TEST_DATABASE_URL)
pytest

# Only the real-PostgreSQL idempotency concurrency tests
TEST_DATABASE_URL="postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/DISPOSABLE_DB" \
    pytest tests/test_idempotency_postgres.py -m postgres
```

`TEST_DATABASE_URL` must point at a **disposable** PostgreSQL database — never
production or a shared Supabase database.

Migration sanity checks (against a disposable database):

```bash
alembic heads
alembic history
DATABASE_URL="postgresql+psycopg://.../DISPOSABLE_DB" alembic upgrade head
```
