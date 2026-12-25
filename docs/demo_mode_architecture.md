# Vatasara Demo Mode Architecture

> **Design goal:** Exercise the **real** FastAPI backend, PostgreSQL schema, Supabase ES256 authentication, and RBAC pipeline using a dedicated read-only demo viewer identity and an isolated illustrative demo farm. **Zero mock frontend data, zero auth bypasses, zero database migrations.**

---

## 1. Required Database Changes
**None.** All 32 existing PostgreSQL tables (Alembic `0001`–`0012`) already support:
- Read-only scoped roles (`farm_memberships.membership_role = 'viewer'`, `cooperative_memberships.membership_role = 'coop_viewer'`).
- Standard non-privileged user (`users.platform_role = 'standard'`).
- All domain modules: animals, complication categories, reproductive events, complications, recovery cases, follow-ups, reminder jobs, interventions, drug declarations, welfare rule versions & historical monthly tiers, inspector field checks, digital welfare passports, verified NGOs, calves, calf adoptions, cooperative bonus runs, published milk batches & public QR codes, and grounded AI summaries.

## 2. Backend Security & Isolation Model
Configured via `backend/.env` (all default to disabled/empty):
- `DEMO_ENABLED=false`
- `DEMO_USER_AUTH_SUBJECT=""` (**primary immutable Supabase Auth user UUID (`sub` claim)**)
- `DEMO_USER_EMAIL=""` (optional secondary defense-in-depth email check)
- `DEMO_FARM_ID=""` (optional strict UUID pin for the single demo farm)
- `DEMO_COOPERATIVE_ID=""` (optional strict UUID pin for the single demo cooperative)

Enforcement layers (defense-in-depth):
1. **Real Supabase ES256 Auth:** "Explore Demo" calls the exact same `POST /auth/v1/token?grant_type=password` → `GET /api/v1/auth/me` flow as regular users.
2. **Immutable `sub` Identity Match (`app/core/dependencies.py`):** `is_demo_user()` and `is_demo_claims()` match `auth_subject`/`sub` against `DEMO_USER_AUTH_SUBJECT` first (survives email changes). `DEMO_USER_EMAIL` is retained as a secondary guard (and logs a warning if used as fallback when `DEMO_USER_AUTH_SUBJECT` is unset).
3. **Centralized Read-Only Guard (`app/core/dependencies.py`):** In `get_current_user()`, if `is_demo_user(user, settings)` is `True` and `request.method` is **not** in `{"GET", "HEAD", "OPTIONS"}`, the backend rejects with **`403 Forbidden`** (`"Demo mode is read-only. Modifications, deletions, and uploads are disabled."`). AST-verified across **all 62/63** mutation routes (the 63rd, `POST /api/v1/auth/provision`, enforces `is_demo_claims()` directly).
4. **Admin & Membership Bypass Prevention:** `require_platform_admin()` and `list_farm_memberships_for_actor()` explicitly reject demo identities with `403`, even if a DB row were misconfigured.
5. **Cross-Farm / Cross-Coop Pinning Everywhere:** `DEMO_FARM_ID` and `DEMO_COOPERATIVE_ID` are enforced in `require_farm_membership`, `require_cooperative_membership`, `require_active_farm_member`, `GET /auth/me`, `GET /farms`, `GET /cooperatives`, `GET /calf-adoptions` (with `verified_ngo_ids` forced empty), and `GET /smart-shed/analytics/welfare`.
6. **Public Credential Risk & Rate Limiting:** `NEXT_PUBLIC_DEMO_EMAIL` / `NEXT_PUBLIC_DEMO_PASSWORD` are intentionally embedded in the browser JS bundle when configured. Enable Supabase Auth rate limiting / CAPTCHA in production-facing demos, never reuse real or privileged credentials, and keep the demo account strictly read-only and isolated.
7. **Session Isolation on Sign Out:** `signOut()` clears `access_token`, `refresh_token`, `selected_farm_id`, and `vatasara.smart_shed.last_job.*` from browser storage so demo state never leaks to a subsequent user.

## 3. Idempotent Seed Dataset (`backend/scripts/seed_demo.py`)
- Requires explicit `--confirm` (supports `--dry-run`) so it cannot accidentally run against production.
- Uses deterministic UUID5 identifiers and idempotent lookups so re-running never duplicates records.
- Marks illustrative records clearly (`[ILLUSTRATIVE DEMO]`, `DEMO-...` tags/codes).
- Uses 2 non-loginable attribution users (`is_active=False`, `auth_subject="seed-demo-*-no-login"`) for vet verification and bonus-run maker-checker foreign keys.
- Leaves **Smart Shed CCTV** unseeded (no fake videos or detections).

## 4. Module Coverage Matrix
| Module | Seeded Data | Demo Behavior |
| --- | --- | --- |
| Dashboard | Farm, 8 animals, cases, reminders, welfare tiers, calves | Full read-only KPIs & lists |
| Animals & Profile | 8 cattle/buffalo across ages, breeds, sexes, statuses | Read-only directory, timelines, passports, grounded AI summary |
| Breeding / Repro | 12+ events & 3 complications across 6 months | Read-only timeline; write forms hidden |
| Recovery & Media | 3 cases (`planned`/`overdue`/`completed`), 5 follow-ups, 2 reminders, 4 interventions, 3 drug declarations | Read-only lists; media upload/delete disabled |
| Welfare | 1 approved rule version, 3 monthly tiers (`bronze`/`silver`/`gold`) | Read-only tiers/rules; field checks restricted (`403` for `viewer`) |
| Calf Care | 1 verified NGO, 3 calves (2M/1F), 2 adoption lifecycles | Read-only profiles & statuses |
| Traceability & QR | 1 approved bonus run, 1 published batch (`DEMO-QR-2026-001`) | Read-only batch, bonus run, public QR verification |
| Reports | Derived live from loaded animals, tiers, cases, calves | Real-data summary charts + CSV exports |
| Smart Shed | None (disabled by default) | Honest disabled / empty state (no fake camera feeds) |
| Settings | Demo viewer profile & farm metadata | Read-only notice; farm creation/editing disabled |
