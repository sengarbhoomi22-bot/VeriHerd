# VeriHerd Frontend-to-Backend Mapping & Architecture

> **Source of Truth:** `docs/backend_frontend_api_contract.md` (`85` paths, `110` operations, `143` OpenAPI schemas/enums, commit `f9322d6`).

---

## 1. Existing Reusable UI Primitives (Preserved)

- `src/components/ui/*`: `badge.tsx`, `button.tsx`, `card.tsx`, `dialog.tsx`, `dropdown-menu.tsx`, `empty-state.tsx`, `input.tsx`, `label.tsx`, `select.tsx`, `separator.tsx`, `table.tsx`, `tabs.tsx`, `textarea.tsx`, `tooltip.tsx`.
- `src/components/shared/*`: `page-header.tsx`, `stat-card.tsx`, `status-badge.tsx`, `ethical-notice.tsx`.
- `src/lib/csv.ts`, `src/lib/utils.ts`.

---

## 2. Target Frontend Architecture (`frontend/src/`)

- **Types (`src/types/api.ts`):** Exact TypeScript interfaces and literal unions mirroring the 143 backend OpenAPI schemas (`snake_case` matching FastAPI DTOs directly to eliminate drift).
- **HTTP Client (`src/lib/api-client.ts`):** Centralized `fetch` wrapper using `NEXT_PUBLIC_API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`), attaching `Authorization: Bearer <access_token>`, `X-Request-ID`, optional `Idempotency-Key`, `AbortSignal`, and normalizing `400/401/403/404/409/422/429/500/502/503` errors into `ApiError`.
- **Auth & Farm Context (`src/contexts/auth-context.tsx`):**
  - Supports Supabase email/password sign-in (`NEXT_PUBLIC_SUPABASE_URL` + `NEXT_PUBLIC_SUPABASE_ANON_KEY` via `/auth/v1/token?grant_type=password` & `refresh_token`) as well as direct ES256 Bearer token entry for local/staging testing.
  - Hydrates `GET /api/v1/auth/me` (`CurrentUserResponse`: `user`, `farm_memberships`, `cooperative_memberships`).
  - Manages `selectedFarmId` (validated against active `farm_memberships`) and exposes `currentFarmRole` (`owner` | `farmer` | `veterinarian` | `inspector`) + `isPlatformAdmin` + `cooperativeMemberships`.
  - Redirects unauthenticated users on protected routes to `/login` and handles `401` session expiration cleanly.
- **API Services (`src/services/veriherd-api.ts`):** Typed methods grouped by domain (`auth`, `farms`, `cooperatives`, `animals`, `reproduction`, `recovery`, `interventions`, `media`, `welfare`, `passports`, `calfcare`, `traceability`, `ai`, `smartShed`).

---

## 3. Page-to-Endpoint Mapping

| Route | Nav Label | Primary Backend Endpoints | Required Auth / Role | Unsupported / Omitted UI |
|---|---|---|---|---|
| `/login` | — | Supabase Auth (`/auth/v1/token`) -> `GET /api/v1/auth/me`, `GET /api/v1/health` | Public | No local fake role switcher |
| `/dashboard` | Today | `GET /farms/{farm_id}`, `GET /farms/{farm_id}/animals`, `GET /farms/{farm_id}/recovery-cases`, `GET /farms/{farm_id}/reminders`, `POST /farms/{farm_id}/reminders/sync-overdue`, `POST /reminders/{id}/acknowledge`, `GET /farms/{farm_id}/welfare-tiers`, `GET /farms/{farm_id}/calves` | Authenticated + active `FarmMembership` | No cross-farm aggregation; no invented KPIs or fake alerts |
| `/animals` | Animals | `GET /farms/{farm_id}/animals` (`status`, `species`, `limit`, `offset`), `POST /farms/{farm_id}/animals` | Active member (`owner`/`farmer` to register) | No unsupported `lactationNumber`/`weightKg`/`housingPen` fields |
| `/animals/[id]` | Animal Profile | `GET/PATCH /animals/{id}`, `GET /animals/{id}/timeline`, `GET/POST /animals/{id}/reproductive-events`, `GET/POST /animals/{id}/interventions`, `GET /animals/{id}/transfers`, `POST /animals/{id}/transfers`, `POST /animal-transfers/{id}/{accept,reject,cancel}`, `POST /animals/{id}/report-death`, `PATCH /animals/{id}/death-verification`, `POST /animals/{id}/passports`, `GET/POST /animals/{id}/ai-summaries` | Active member of animal's farm; role-gated mutations (`vet` for death verify, `owner` for transfers) | No invented `reproductiveStatus` summary field |
| `/welfare` | Welfare | `GET /welfare-rule-versions`, `POST/PATCH /welfare-rule-versions*` (`platform_admin`), `GET /farms/{farm_id}/welfare-tiers`, `POST /farms/{farm_id}/welfare-tiers/calculate`, `GET /farms/{farm_id}/field-checks`, `POST /farms/{farm_id}/field-checks` | Active member (`owner`/`vet` calculate, `inspector` field check, `platform_admin` rules) | No fabricated 4-principle monthly trend chart |
| `/reproductive-care` | Breeding | Animal selector (`GET /farms/{farm_id}/animals`) -> `GET/POST /animals/{id}/reproductive-events` (`Idempotency-Key`), `GET /reproductive-events/{id}`, `PATCH /reproductive-events/{id}/verification`, `GET/POST /reproductive-events/{id}/complications`, `PATCH /complications/{id}/verification`, `GET /complication-categories`, `POST /reproductive-events/{id}/recovery-cases` | Active member (`owner`/`farmer`/`vet` write, `vet` verify) | No CCTV estrus detection, no fertility risk scores |
| `/recovery` | Recovery | `GET /farms/{farm_id}/recovery-cases`, `GET/PATCH /recovery-cases/{id}`, `POST /recovery-cases/{id}/close`, `GET/POST /recovery-cases/{id}/followups` (`Idempotency-Key`), `POST /followups/{id}/{complete,cancel}`, `PATCH /followups/{id}/verification`, `GET/POST /farms/{farm_id}/reminders*`, `GET/POST /farms/{farm_id}/drug-declarations`, `PATCH /drug-declarations/{id}/verification`, `POST /farms/{farm_id}/media`, `POST /media/{id}/upload-url`, `GET /media/{id}/download-url`, `DELETE /media/{id}` | Active member (`vet` closes cases & verifies followups/drugs) | No medical diagnoses or dosage recommendations |
| `/alerts` | *(Redirects/aliases to `/recovery?tab=reminders`)* | `GET /farms/{farm_id}/reminders`, `POST /farms/{farm_id}/reminders/sync-overdue`, `POST /reminders/{id}/acknowledge` | Active member (`owner`/`vet` acknowledge) | No synthetic `Behaviour Anomaly` / `Environmental Alert` items |
| `/calfcare` | Calf Care | `GET/POST /farms/{farm_id}/calves`, `POST /calves/{id}/adoptions`, `GET /calf-adoptions`, `POST /calf-adoptions/{id}/{claim,handover,survival-check}`, `GET/POST /ngo-organizations`, `PATCH /ngo-organizations/{id}/verification`, `GET/POST /ngo-organizations/{id}/memberships` | Farm `owner`/`vet` + verified NGO roles + `platform_admin` | No unverified sponsorship/adoption fields |
| `/smart-shed` | Smart Shed | `POST /smart-shed/videos/upload?farm_id=...`, `GET /smart-shed/videos/{id}`, `POST /smart-shed/videos/{id}/process`, `GET /smart-shed/jobs/{id}`, `.../detections`, `.../behaviors`, `.../animals/{track_id}/timeline`, `.../analytics`, `.../welfare`, `.../output`, `GET /smart-shed/analytics/welfare?farm_id=...` | ES256 + active farm member (`owner`/`farmer`/`vet` write; any member read) | Recorded video only; `SMART_SHED_ENABLED=false` shows honest disabled state; `FEEDING`/`DRINKING` unavailable; temporary `track_id`s never linked to `Animal.id` |
| `/traceability` | Traceability | `GET /cooperatives`, `GET/POST /cooperatives/{id}/milk-batches`, `POST /milk-batches/{id}/shares`, `POST /milk-batches/{id}/publish`, `GET/POST /cooperatives/{id}/bonus-runs`, `POST /bonus-runs/{id}/{calculate,approve}`, `GET /passports/{id}`, `POST /passports/{id}/consents`, `POST /passport-consents/{id}/revoke` | Coop member / `coop_admin`; passport owner/consent | QR lookup uses `public_qr_code` on `/traceability/[batchId]` |
| `/traceability/[batchId]` | Public QR | `GET /api/v1/public/milk-batches/{public_qr_code}` | **Public** (no auth) | Only `published` batches; zero farmer PII |
| `/reports` | Reports | Composed from selected farm's `/animals`, `/welfare-tiers`, `/recovery-cases`, `/calf-adoptions`, `/smart-shed/analytics/welfare`, `/cooperatives/{id}/milk-batches`, and `/animals/{id}/ai-summaries` | Active farm/coop member | CSV export via client `csv.ts`; AI summaries clearly labeled as grounded DB summaries, not diagnoses |
| `/settings` | Settings | `GET /auth/me`, `GET/PATCH /farms/{farm_id}`, `GET/POST/PATCH /farms/{farm_id}/memberships`, `GET/POST/PATCH /cooperatives*`, `POST/PATCH /complication-categories*` | Member / `owner` / `coop_admin` / `platform_admin` | No backend user-preferences endpoint; no demo/mock toggle |
