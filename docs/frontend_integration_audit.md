# VeriHerd Frontend: Stage 2 Backend Integration Audit

> **Branch:** `integration/phase-1-backend` | **Backend Checkpoint:** `f9322d6` (`85` paths, `110` operations, `143` schemas)
> **Scope:** Stage 2 integration audit + Stage 3 (`H-1`–`H-5`) + Stage 4 (`M-1`–`M-5`) resolution. No backend changes or mock data were introduced.

---

## 0. Stage 3 & Stage 4 Resolution Summary (`H-1`–`H-5`, `M-1`–`M-5` Fixed)

- **H-1 (Fixed):** Cleared farm-scoped selections (`selectedAnimalId`, `selectedCaseId`, `motherId`) and dependent form/list state on `selectedFarmId` changes in `reproductive-care/page.tsx`, `recovery/page.tsx`, and `calfcare/page.tsx`, with `AbortController` guards.
- **H-2 (Fixed):** Added `Accept` / `Reject` / `Cancel` transfer buttons (`owner`, with confirmation) and vet `Verify` / `Flag` buttons on interventions (`veterinarian`) in `animals/[id]/page.tsx`.
- **H-3 (Fixed):** Added `+ Complication` creation dialog (`POST /reproductive-events/{id}/complications`) and vet `Approve (Vet)` verification (`PATCH /complications/{id}/verification`) in `reproductive-care/page.tsx`.
- **H-4 (Fixed):** Added `Claim (NGO)`, `Record Handover`, `Record Survival Check`, and NGO `Members` management dialogs in `calfcare/page.tsx`.
- **H-5 (Fixed):** Added `+ Farm Share` (`addBatchFarmShare`), share-gated `Publish`, `BonusRun` create/calculate/approve/detail, and `Passports & Consents` lookup/grant/revoke workflows in `traceability/page.tsx`.
- **M-1 (Fixed):** Added single-flight `refresh_token` exchange (`tryRefreshSession`) on `401` / bootstrap in `auth-context.tsx`, clearing stale tokens if refresh fails.
- **M-2 (Fixed):** Added `platform_admin`-gated `Create Rule Version` modal (`createRuleVersion`) and optional `indicator_inputs` JSON editor in `welfare/page.tsx`.
- **M-3 (Fixed):** Added `Cancel` on `planned` follow-ups (`cancelFollowup`), `Update Case` modal (`updateCase`), and `Lookup Media` (`GET /media/{id}`) in `recovery/page.tsx`.
- **M-4 (Fixed):** Added `Load Job` (`getJobStatus(jobId)`) and `sessionStorage` per-farm job recovery across page refresh in `smart-shed/page.tsx`.
- **M-5 (Fixed):** Added `owner`-gated `Save Farm Settings` (`PATCH /farms/{id}`), `Add Member` (`POST /farms/{id}/memberships`, enforcing Policy 1 vet/inspector `platform_admin` restriction), and `Suspend`/`Activate` (`PATCH /farms/{id}/memberships/{id}`) in `settings/page.tsx`.
- **Remaining Unresolved Findings:** `L-1`–`L-2` (low-severity cleanup/charts) remain open; live PostgreSQL/Supabase runtime flows remain unverified without environment credentials.

---

## 1. Verification Status & Methodology

- **Verified statically:** All `110` `apiRequest` calls in `frontend/src/services/veriherd-api.ts` matched `110/110` OpenAPI `(method, path)` operations (`0` mismatches). All `15` Next.js routes verified for zero `mock-data`, `use-veriherd-store`, or `SERVICE_ROLE` references.
- **Verified through automated checks:** Frontend `tsc --noEmit` (`0` errors), `next lint` (`0` warnings/errors), `next build` (`16/16` pages compiled); Backend `pytest -v` (`231 passed, 15 skipped`).
- **Not verified against a live running backend + PostgreSQL + Supabase:** `DATABASE_URL`, `TEST_DATABASE_URL`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_ANON_KEY` are not configured in this environment, so live end-to-end browser-to-PostgreSQL/Supabase runtime flows remain unverified.

---

## 2. Dedicated Authentication & Security Audit

- **Token Signing & JWKS (`backend/app/core/security.py`):** Backend strictly enforces `ES256` (`EC P-256 / SECP256R1`) via HTTPS JWKS (`${SUPABASE_URL}/auth/v1/.well-known/jwks.json`), validating `exp`, `nbf`, `iat`, `iss`, `aud="authenticated"`, and `sub`.
- **Supabase Login Compatibility (`frontend/src/contexts/auth-context.tsx:130-165`):** `signInWithPassword` calls `${SUPABASE_URL}/auth/v1/token?grant_type=password` and hydrates `GET /api/v1/auth/me`. Compatible **only** when the Supabase project uses asymmetric ES256 JWT signing keys (legacy HS256 Supabase tokens will be rejected with `401`).
- **Secret Isolation:** `SUPABASE_SERVICE_ROLE_KEY` is never referenced or exposed anywhere in `frontend/src/`.
- **Session Expiration & Refresh:** `auth-context.tsx:156` stores `REFRESH_STORAGE_KEY` in `localStorage`, but **never** calls `/auth/v1/token?grant_type=refresh_token` before or on `401` (classified `MEDIUM` below).
- **Protected Routes & Farm Context (`app-shell.tsx:17-37`, `auth-context.tsx:86-102`):** Unauthenticated users are redirected to `/login` for all routes except `/login` and `/traceability/[batchId]`. `selectedFarmId` is validated against `CurrentUserResponse.farm_memberships` on hydration.

---

## 3. Module-by-Module Integration Matrix

| Module | API Contract | Auth / Permissions | Runtime Verification | Issues |
|---|---|---|---|---|
| **Login & Auth** (`/login`, `auth-context.tsx`) | `POST /auth/v1/token` (Supabase), `GET /auth/me` (`CurrentUserResponse`) | ES256 Bearer JWT; redirects unauthenticated users | Statically verified (`tsc`, `build`); live Supabase login unverified (no credentials) | **M-1** (no `refresh_token` flow) |
| **Dashboard / Today** (`/dashboard`) | `GET /farms/{id}`, `.../animals`, `.../recovery-cases`, `.../reminders`, `.../welfare-tiers`, `.../calves`, `POST .../sync-overdue`, `POST /reminders/{id}/acknowledge` | Farm-scoped; `sync-overdue` (`owner`/`farmer`/`vet`), `acknowledge` (`owner`/`vet`) | Statically verified; live DB unverified | None (`Promise.allSettled` avoids `0` on error) |
| **Animals & Profile** (`/animals`, `/animals/[id]`) | `GET/POST /farms/{id}/animals`, `GET/PATCH /animals/{id}`, `timeline`, `reproductive-events`, `interventions`, `transfers`, `report-death`, `death-verification`, `passports`, `ai-summaries` | `owner`/`farmer` writes; `vet` death verify; `owner` transfer | Statically verified; live DB unverified | **H-2** (no transfer accept/reject/cancel UI; no intervention verify UI) |
| **Welfare** (`/welfare`) | `GET /welfare-rule-versions`, `PATCH .../approve`, `GET/POST /farms/{id}/welfare-tiers*`, `GET/POST /farms/{id}/field-checks` | `owner`/`vet` calculate; `inspector` field check; `platform_admin` approve | Statically verified; live DB unverified | **M-2** (no `createRuleVersion` UI; `calculateTier` omits `indicator_inputs` editor) |
| **Breeding / Repro Care** (`/reproductive-care`) | `GET /farms/{id}/animals`, `GET /complication-categories`, `GET/POST /animals/{id}/reproductive-events` (`Idempotency-Key`), `verifyEvent`, `listComplications`, `openCase` | `owner`/`farmer`/`vet` write; `vet` verify | Statically verified; live DB unverified | **H-1** (stale `selectedAnimalId` on farm switch), **H-3** (no `createComplication`/`verifyComplication` UI) |
| **Recovery & Media** (`/recovery`, `/alerts`) | `GET /farms/{id}/recovery-cases`, `closeCase`, `listFollowups`, `scheduleFollowup` (`Idempotency-Key`), `completeFollowup`, `verifyFollowup`, `reminders`, `drug-declarations`, `media` (`upload-url`, `download-url`, `delete`) | `vet` closes cases & verifies followups/drugs; signed URLs server-side only | Statically verified; backend media tests passed (`9 passed`); live Supabase bucket unverified | **H-1** (stale `selectedCaseId` on farm switch), **M-3** (`cancelFollowup`/`updateCase` missing; uploaded media list not durable across refresh) |
| **Calf Care** (`/calfcare`) | `GET/POST /farms/{id}/calves`, `listCalfForAdoption`, `listAdoptions`, `listNgos`, `registerNgo`, `verifyNgo` | `owner`/`farmer`/`vet` register calf; `owner` list adoption; `platform_admin` verify NGO | Statically verified; live DB unverified | **H-1** (stale `motherId` on farm switch), **H-4** (no `claimAdoption`, `recordHandover`, `recordSurvivalCheck`, or NGO membership UI) |
| **Smart Shed** (`/smart-shed`) | `uploadVideo` (`farm_id` query), `processVideo`, `getJobStatus`, `getJobAnalytics`, `getJobWelfare`, `getWelfareAnalytics` (`farm_id`), `getJobOutputBlob`, `getAnimalTimeline`, `getAnimalWelfare` | ES256 JWT + farm membership; `503` disabled state; temporary `track_id`s; `FEEDING`/`DRINKING` unavailable; scoring disabled | Statically verified; backend Smart Shed security/pipeline tests passed (`42 passed`); live ML run unverified | **M-4** (previously uploaded videos/jobs not listed after page reload — backend has no `GET /smart-shed/jobs` list endpoint) |
| **Traceability & QR** (`/traceability`, `/traceability/[batchId]`) | `GET /cooperatives`, `listMilkBatches`, `createMilkBatch`, `publishMilkBatch`, `listBonusRuns`, `GET /public/milk-batches/{qr}` | `coop_admin` batch/bonus mutations; public QR unauthenticated & PII-free | Statically verified; live DB unverified | **H-5** (no `addBatchFarmShare` UI, causing `publishMilkBatch` to fail `422`; no bonus run `create`/`calculate`/`approve` UI; no `Passport` viewer/consent UI) |
| **Reports** (`/reports`) | `listForFarm`, `listFarmTiers`, `listFarmCases`, `listFarmCalves` + CSV export | Farm-scoped | Statically verified; live DB unverified | **L-1** (no print/summary charts beyond CSV export) |
| **Settings** (`/settings`) | `GET /auth/me`, `GET /farms/{id}`, `POST /farms`, `GET /farms/{id}/memberships` | `owner`/`platform_admin` memberships | Statically verified; live DB unverified | **M-5** (no `updateFarm`, `createMembership`, or `updateMembership` UI) |

---

## 4. Prioritized Findings & Recommended Corrections

*(No **CRITICAL** security, unauthenticated access, cross-farm leakage, or service-role exposure defects were found.)*

### HIGH Findings
1. **H-1 — Stale selected entity IDs across farm switches**
   - **Files:** `frontend/src/app/reproductive-care/page.tsx:72-74`, `frontend/src/app/recovery/page.tsx:94-96`, `frontend/src/app/calfcare/page.tsx:77-79`
   - **Backend Contract:** All farm-scoped child resources return `404` if accessed under a different farm.
   - **Current Behavior:** Switching `selectedFarmId` in `Topbar` only sets `selectedAnimalId` / `selectedCaseId` / `motherId` when falsy (`&& !selectedAnimalId`), leaving the previous farm's UUID active and triggering `404` error toasts.
   - **Correction:** Reset `selectedAnimalId` / `selectedCaseId` / `motherId` to `""` (or `items[0]?.id ?? ""`) whenever `selectedFarmId` changes.

2. **H-2 — Incomplete Animal Transfer & Intervention Verification UI**
   - **Files:** `frontend/src/app/animals/[id]/page.tsx:375-420`
   - **Backend Contract:** `POST /animal-transfers/{id}/accept|reject|cancel` and `PATCH /interventions/{id}/verification` (`veterinarian`).
   - **Current Behavior:** Transfers can be initiated and listed, and interventions can be created and listed, but there are no UI action buttons to accept/reject/cancel pending transfers or vet-verify interventions.
   - **Correction:** Add `Accept` / `Reject` / `Cancel` buttons on pending transfers (role-gated to `owner`) and `Verify` / `Flag` buttons on `not_verified` interventions (role-gated to `veterinarian`).

3. **H-3 — Missing Complication Creation & Verification UI in Breeding**
   - **Files:** `frontend/src/app/reproductive-care/page.tsx:250-325`
   - **Backend Contract:** `POST /reproductive-events/{id}/complications` and `PATCH /complications/{id}/verification` (`veterinarian`).
   - **Current Behavior:** Complications are displayed, but cannot be created or vet-verified from the UI.
   - **Correction:** Add a "Record Complication" form using `categories` from `GET /complication-categories` and a vet-only "Approve Category" button.

4. **H-4 — Incomplete Calf Adoption Lifecycle UI**
   - **Files:** `frontend/src/app/calfcare/page.tsx:215-245`
   - **Backend Contract:** `POST /calf-adoptions/{id}/claim`, `handover`, `survival-check`, and `POST /ngo-organizations/{id}/memberships`.
   - **Current Behavior:** Adoptions are read-only after listing; verified NGOs cannot claim, record handover, or record survival checks in the UI.
   - **Correction:** Add role-gated `Claim`, `Record Handover`, and `Record Survival Check` dialogs on `/calfcare`.

5. **H-5 — Milk Batch Publish Blocked Without `addBatchFarmShare` UI**
   - **Files:** `frontend/src/app/traceability/page.tsx:130-140`, `backend/app/services/traceability.py:495-521`
   - **Backend Contract:** `POST /milk-batches/{id}/publish` requires at least one farm share (`POST /milk-batches/{id}/shares`) summing to `100%` or `batch.total_volume`, otherwise returns `422`.
   - **Current Behavior:** `/traceability` has `Create Draft Batch` and `Publish` buttons, but no UI to add farm shares, so `Publish` always fails with `422`.
   - **Correction:** Add an `Add Farm Share` dialog on draft batches plus `Create / Calculate / Approve` controls for `BonusRun`s and a `Passport` lookup/consent view.

### MEDIUM Findings
- **M-1 — Unused `refresh_token` in AuthContext** (`frontend/src/contexts/auth-context.tsx:155-158`): Implement silent token refresh via `${SUPABASE_URL}/auth/v1/token?grant_type=refresh_token` before clearing session on expiry.
- **M-2 — Welfare Rule Creation & `indicator_inputs` Editor** (`frontend/src/app/welfare/page.tsx:100-145`): Add `createRuleVersion` modal for `platform_admin` and optional JSON/key-value `indicator_inputs` fields in `calculateTier`.
- **M-3 — Follow-up Cancel / Case Update & Media Reload Persistence** (`frontend/src/app/recovery/page.tsx:170-260`): Add `cancelFollowup` / `updateCase` buttons, and allow looking up an existing `media_id` via `GET /media/{media_id}` (since backend has no farm media list endpoint).
- **M-4 — Smart Shed Job Lookup by ID** (`frontend/src/app/smart-shed/page.tsx`): Since backend has no `GET /smart-shed/jobs` list endpoint, add a "Load Existing Job ID" input calling `GET /smart-shed/jobs/{job_id}` so operators can revisit completed jobs after page refresh.
- **M-5 — Farm Update & Membership Management UI** (`frontend/src/app/settings/page.tsx:100-150`): Add `PATCH /farms/{farm_id}` edit form and `POST/PATCH /farms/{farm_id}/memberships` controls for `owner`/`platform_admin`.

### LOW Findings
- **L-1 — Legacy Unused Mock Files** (`frontend/src/data/mock-data.ts`, `frontend/src/hooks/use-veriherd-store.tsx`, `frontend/src/lib/services/api.ts`, and unused `src/components/{alerts,animals,calfcare,dashboard,reproductive,smart-shed,welfare}`): Not imported by any active route, but should be removed or archived in a cleanup pass to prevent accidental imports.
- **L-2 — Reports Visualizations** (`frontend/src/app/reports/page.tsx`): Currently provides CSV exports only; add real-data Recharts bar/summary views derived from loaded farm records (never synthetic trend data).
