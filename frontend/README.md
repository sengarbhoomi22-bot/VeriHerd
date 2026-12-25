# VeriHerd – ReproCare 360 Frontend

Ethical dairy animal welfare, lifetime reproductive care, and milk batch traceability platform built with Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, Radix/shadcn UI primitives, Lucide React, Recharts, and `qrcode.react`.

> **Backend Integration Status:** All active routes under `src/app/` are connected directly to the FastAPI backend (`/api/v1`) via `src/services/veriherd-api.ts` and authenticate via Supabase Auth (**ES256 JWT**). Zero mock data is used in active routes. Smart Shed CCTV remains gated by `SMART_SHED_ENABLED=false` on the backend by default.

## Implemented Routes

| Route | Module |
| --- | --- |
| `/login` | Supabase Email/Password sign-in, account creation (`signUp`), and ES256 JWT token sign-in (with idempotent `POST /api/v1/auth/provision`) |
| `/dashboard` | Selected-farm operational overview, reminders/overdue sync, and first-farm onboarding state when the user has zero farm memberships |
| `/animals` | Farm-scoped animal directory (filter/search/sort/paginate) and registration modal |
| `/animals/[id]` | Lifetime animal profile, timeline, reproductive events, interventions (vet verify/flag), transfers (accept/reject/cancel), death report/verification, passports, and grounded AI summaries |
| `/reproductive-care` | Reproductive events (`Idempotency-Key`), complications creation & vet verification, recovery case initiation |
| `/recovery` | Recovery cases, follow-ups (`Idempotency-Key`, cancel/complete/verify), reminders, drug declarations, and private Supabase Storage media signed URLs/lookup |
| `/alerts` | Redirects to `/recovery?tab=reminders` |
| `/welfare` | Welfare rule versions (`platform_admin` create/approve), farm welfare tier calculation, and inspector field checks |
| `/calfcare` | Male calf profiles, NGO registration/verification, NGO memberships, and adoption claim/handover/survival checks |
| `/smart-shed` | Gated recorded-video prototype upload/processing, job status polling & restart-safe recovery, per-track timeline & welfare evidence (`FEEDING`/`DRINKING` remain `UNAVAILABLE`) |
| `/traceability` | Cooperative milk batches, farm shares, publish gating, bonus runs, and digital welfare passport lookup/consent management |
| `/traceability/[batchId]` | Public unauthenticated PII-free milk batch QR verification page |
| `/reports` | Live farm operational CSV exports (animals, welfare tiers, recovery cases, calves) |
| `/settings` | User profile, copyable `User ID`, register first/new farm (`POST /api/v1/farms`), update farm metadata, and farm membership management |

## Quick Start

1. Copy `.env.example` to `.env.local` and configure:
   - `NEXT_PUBLIC_API_BASE_URL` (default: `http://127.0.0.1:8000/api/v1`)
   - `NEXT_PUBLIC_SUPABASE_URL` (your Supabase project URL — must use **ES256** asymmetric JWT signing keys)
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY` (your Supabase anon/publishable key)
2. Install and start:

```bash
cd frontend
npm ci
npm run dev
```

On Windows PowerShell (if script execution policy blocks `npm`):

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open [http://localhost:3000](http://localhost:3000) (unauthenticated users redirect to `/login`; `/traceability/[batchId]` is public).

## Build & Quality Checks

```bash
npm run typecheck
npm run lint
npm run build
```

## Notes
- Active API client & typed OpenAPI contracts live in `src/lib/api-client.ts`, `src/services/veriherd-api.ts`, and `src/types/api.ts`.
- Legacy mock-foundation files (`src/data/mock-data.ts`, `src/hooks/use-veriherd-store.tsx`, `src/lib/services/api.ts`, `src/types/index.ts`, and several unused component files) remain in the repository untouched and are not imported by any active route.
