# VeriHerd — Vatasara Brand Localization Report

**Date:** 2026-12-28  
**Branch:** `feature/multilingual-support`  
**Base HEAD:** `50ad9e6 we`  
**Mode:** Implemented, validated, **not committed or pushed**.

---

## 1. Translation Key & Final Translations
The existing `t.brand` namespace already existed in `en.ts`, `hi.ts`, and `mr.ts` — no new keys were needed:

| Key | English (`en`) | Hindi (`hi`) | Marathi (`mr`) |
|---|---|---|---|
| `brand.name` | `Vatasara` | `वातसारा` | `वातसारा` |
| `brand.subtitle` | `ReproCare 360` | `रिप्रोकेयर 360` | `रिप्रोकेअर 360` |
| `brand.fullName` | `Vatasara – ReproCare 360` | `वातसारा – रिप्रोकेयर 360` | `वातसारा – रिप्रोकेअर 360` |

**Marathi spelling note:** The prompt mentioned checking `वत्सारा` against the intended brand pronunciation. Because the English brand name is **Vatasara** (`va-ta-sa-ra`, with a long *ā* after *t* — not *vatsara*) and the existing Marathi dictionary (`mr.ts`) already uses **`वातसारा`** across `brand.name`, `brand.fullName`, and `dashboard.welcomeTitle`, this implementation preserves **`वातसारा`** for pronunciation accuracy and consistency. If the team prefers `वत्सारा`, updating `mr.ts` lines 39–41 is a single-line change.

**Additional minor observation:** `frontend/src/i18n/translations/mr.ts:121` contains a small typo (`"वातसाराध्ये आपले स्वागत आहे"` instead of `"वातसारामध्ये आपले स्वागत आहे"`). Left untouched to keep this change strictly scoped.

---

## 2. Files Inspected & Modified

**Modified (7):**
1. `frontend/src/components/layout/app-shell.tsx` — `${BRAND.name}` → `${t.brand.name}` in session-verification loading label (removed unused `BRAND` import).
2. `frontend/src/components/layout/route-meta.ts` — replaced all 14 `BRAND.name` breadcrumb/fallback references with `const brandName = t?.brand.name ?? BRAND.name`.
3. `frontend/src/components/layout/topbar.tsx` — `headerTitle` fallback and `${BRAND.name} User` fallback now use `t.brand.name` (removed unused `BRAND` import).
4. `frontend/src/components/shared/state-views.tsx` — `OfflineNotice` default message now uses `t.brand.name` (removed unused `BRAND` import).
5. `frontend/src/app/dashboard/page.tsx` — empty-farm welcome heading now uses `t.brand.name` (removed unused `BRAND` import).
6. `frontend/src/app/login/page.tsx` — 3 success toasts (`emailVerified`, `signedInTo`, `enteredDemoMode`) and `resetPasswordDescription` now use `t.brand.name`.
7. `frontend/src/app/traceability/[batchId]/page.tsx` — page `<h1>` now uses `t.brand.name` (removed unused `BRAND` import).

**Already localized (inspected, unchanged):**
- `frontend/src/components/layout/sidebar.tsx` (lines 112, 115 already use `t.brand.name` and `t.brand.subtitle`).
- `frontend/src/components/layout/app-shell.tsx` footer (already uses `t.brand.fullName`).

---

## 3. Intentionally Unchanged Technical References
- `frontend/src/app/layout.tsx:16` — static Next.js SSR metadata `siteName: BRAND.name`.
- `frontend/src/lib/brand.ts` — canonical English/storage branding constants (`storagePrefix: "vatasara"`).
- `frontend/src/lib/config.ts`, `frontend/src/lib/api-client.ts`, `frontend/src/services/vatasara-api.ts` — API client identifiers and error fallback.
- `frontend/src/app/reports/page.tsx` — CSV download filenames (`vatasara_*.csv`).
- `frontend/src/app/smart-shed/page.tsx` — `sessionStorage` keys and `.mp4` download filename (`vatasara-smart-shed-${job.job_id}.mp4`).
- `frontend/src/components/reproductive/add-event-dialog.tsx` — unimported prototype component.
- `frontend/src/types/{api,index}.ts` — comments only.

---

## 4. Validation Results
- **Remaining active `BRAND.name` / hardcoded `Vatasara` search:** Zero active UI leaks remaining (only the technical references listed in Section 3 and the optional `t?.brand.name ?? BRAND.name` fallback in `route-meta.ts`).
- **Dictionary parity:** Unchanged (`en` / `hi` / `mr` dictionaries were not modified; `1,292` leaf keys each with exact parity).
- **TypeScript (`npx tsc --noEmit`):** Pass (`TSC_EXIT:0`).
- **ESLint (`npm run lint`):** Pass (`LINT_EXIT:0`, `✔ No ESLint warnings or errors`).
- **Production build (`npm run build`):** Pass (`BUILD_EXIT:0`, all 16 routes generated cleanly).
- **Diff check (`git diff --check`):** Pass (exit `0`).
- **Browser QA:** Not performed in this session.

---

## 5. Git Status (no commit or push performed)
- **Branch:** `feature/multilingual-support`
- **HEAD:** `50ad9e6 we`
- **Modified (7):**
  - `frontend/src/app/dashboard/page.tsx`
  - `frontend/src/app/login/page.tsx`
  - `frontend/src/app/traceability/[batchId]/page.tsx`
  - `frontend/src/components/layout/app-shell.tsx`
  - `frontend/src/components/layout/route-meta.ts`
  - `frontend/src/components/layout/topbar.tsx`
  - `frontend/src/components/shared/state-views.tsx`
- **Untracked (1):**
  - `docs/brand-localization-report.md`
