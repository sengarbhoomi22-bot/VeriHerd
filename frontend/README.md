# VeriHerd – ReproCare 360 Frontend

Ethical dairy animal welfare, lifetime reproductive care, and milk batch traceability platform built with Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui primitives, Lucide React, Recharts, React Hook Form + Zod, and `qrcode.react`.

> **Prototype Stage Notice:** All records, welfare scores, alerts, and Smart Shed camera feeds displayed in this application are clearly labelled **demo/simulated data** persisted in browser `localStorage`. No backend database calls, live CCTV integrations, automated medical diagnoses, or final welfare scoring algorithms are active yet.

## Implemented Routes

| Route | Module |
| --- | --- |
| `/dashboard` | Cooperative/farm overview, KPIs, provisional welfare & coverage trend, species/recovery charts, follow-ups, alerts, activity timeline |
| `/animals` | Searchable, filterable, sortable, paginated directory of 14 Indian dairy animals + Zod-validated Add Animal modal |
| `/animals/[id]` | Lifetime Animal Profile (identification, reproductive history, calvings, complications, recovery cases, vet visits, welfare indicators, activity) |
| `/reproductive-care` | AI, pregnancy, calving, complication, recovery case, and follow-up workflows + event timeline |
| `/smart-shed` | Phase 2 CCTV prototype preview with clearly labelled simulated feeds, zone overlays, time-budget charts, and integration contract notes |
| `/welfare` | Explainable provisional assessment across 4 principles (Reproductive Health, Calf Care, Feeding, Housing & Comfort) with separate data confidence coverage |
| `/alerts` | Filterable alert queue with review/assign/status updates and linked follow-up management |
| `/calfcare` | Male calf welfare profiles, non-commercial care focus, adoption application modal & workflow |
| `/traceability` | Pooled milk batch transparency, QR code preview, and inline consumer card |
| `/traceability/[batchId]` | Public consumer-facing batch disclosure page |
| `/reports` | 6 report categories with farm/date filters, print-friendly layouts, and CSV export |
| `/settings` | Role perspective switcher, FastAPI environment config preview, ethical boundaries, and demo state reset |

## Quick Start

```bash
cd frontend
npm install
npm run dev
```

On Windows PowerShell (if script execution policy blocks `npm`):

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open [http://localhost:3000](http://localhost:3000) (automatically redirects to `/dashboard`).

## Build & Quality Checks

```bash
npm run typecheck
npm run lint
npm run build
```

## Future FastAPI Integration

Environment variables are documented in `.env.example`:

- `NEXT_PUBLIC_API_BASE_URL` (default: `http://127.0.0.1:8000/api/v1`)
- `NEXT_PUBLIC_APP_MODE` (`demo` during prototype stage)

Data access is isolated in `src/lib/services/api.ts`, and TypeScript DTOs live in `src/types/index.ts`.
