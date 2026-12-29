# VeriHerd — Full Application Browser QA Report

**Date:** 2026-12-28  
**Branch:** `feature/multilingual-support`  
**HEAD:** `ed711f5 hu`  
**Mode:** Read-only QA audit (no application source files modified; not committed or pushed).

---

## 1. Executive Summary
- The Next.js 15 dev server started successfully (`http://localhost:3000`).
- **Live browser QA could NOT be executed** because the Chrome DevTools remote-debugging connection failed (`DevToolsActivePort` missing).
- Automated read-only validation (`npx tsc --noEmit`, `npm run lint`, `npm run build`, `git diff --check`) all **passed with exit code 0** and zero warnings.
- Per QA integrity rules, no route or interaction is marked as browser-tested.

---

## 2. Git Branch & Commit Verification
- **Branch:** `feature/multilingual-support`
- **HEAD:** `ed711f5 hu` (latest login-language-selector commit present)
- **Initial working-tree status:** Clean (`## feature/multilingual-support`)

---

## 3. Browser & Live Preview Setup
- **Browser subagent:** Attempted live Chrome DevTools connection.
- **Status:** **BLOCKED / FAILED**
- **Exact error:**
  ```text
  Could not connect to Chrome. Check if Chrome is running and remote debugging is enabled by going to chrome://inspect/#remote-debugging.
  Cause: Could not find DevToolsActivePort for chrome at C:\Users\Bhoomi Sengar\AppData\Local\Google\Chrome\User Data\DevToolsActivePort
  Cause: ENOENT: no such file or directory, open 'C:\Users\Bhoomi Sengar\AppData\Local\Google\Chrome\User Data\DevToolsActivePort'
  ```

---

## 4. Actual Application URL
- `http://localhost:3000` (started via `npm run dev` in `frontend/`; stopped cleanly before running `npm run build`).

---

## 5. Authentication Status
- **Not reached** (browser connection failed before navigating to `/login` or authenticated routes).

---

## 6. Complete Route Inventory (15 `page.tsx` files)
1. `/` (redirect → `/dashboard`)
2. `/alerts` (redirect → `/recovery?tab=reminders`)
3. `/login`
4. `/dashboard`
5. `/animals`
6. `/animals/[id]`
7. `/welfare`
8. `/reproductive-care`
9. `/calfcare`
10. `/recovery`
11. `/smart-shed`
12. `/traceability`
13. `/traceability/[batchId]`
14. `/reports`
15. `/settings`

---

## 7–15. Live Browser QA Coverage Matrix

| Area | English | Hindi | Marathi | Browser tested? | Result |
|---|---|---|---|---|---|
| Shared layout (sidebar, topbar, breadcrumbs, footer) | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/login` (incl. new `LanguageSelector variant="surface"`) | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/dashboard` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/animals` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/animals/[id]` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/welfare` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/reproductive-care` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/calfcare` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/recovery` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/smart-shed` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/traceability` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/traceability/[batchId]` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/reports` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| `/settings` | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| Language persistence across reload | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |
| Responsive QA (desktop / tablet / mobile) | Not tested | Not tested | Not tested | No | Blocked (Chrome DevTools ENOENT) |

---

## 16. Console & Network Errors
- **Not observed** in browser (connection failed before loading any page).

---

## 17. Defect Register
- **Confirmed application defects:** **0** (none observed).
- **Environment blocker:**
  - **ID:** `ENV-01`
  - **Severity:** High (blocks automated browser QA)
  - **Issue:** Chrome remote debugging is not active (`DevToolsActivePort` missing).
  - **Resolution:** Enable remote debugging in Chrome at `chrome://inspect/#remote-debugging`, then re-run this browser QA pass.

---

## 18. Automated Validation Results (Executed After Stopping Dev Server)
- **`npx tsc --noEmit`:** **Pass** (`TSC_EXIT:0`)
- **`npm run lint`:** **Pass** (`LINT_EXIT:0`, `✔ No ESLint warnings or errors`)
- **`npm run build`:** **Pass** (`BUILD_EXIT:0`, all 16 routes generated cleanly)
- **`git diff --check`:** **Pass** (exit `0`; no application files modified)

---

## 19. Screenshots / Evidence References
- None captured (browser connection could not be established).

---

## 20. Final Recommendation & Prioritized Next Steps
1. Enable Chrome remote debugging at `chrome://inspect/#remote-debugging` (confirm `C:\Users\Bhoomi Sengar\AppData\Local\Google\Chrome\User Data\DevToolsActivePort` exists).
2. Re-run the live browser QA pass to visually inspect `/login`, `/dashboard`, `/animals`, `/animals/[id]`, `/welfare`, `/reproductive-care`, `/calfcare`, `/recovery`, `/smart-shed`, `/traceability`, `/traceability/[batchId]`, `/reports`, and `/settings` across English, Hindi, and Marathi on desktop, tablet, and mobile viewports.
3. Optional minor dictionary cleanup noted previously: `frontend/src/i18n/translations/mr.ts:121` (`"वातसाराध्ये आपले स्वागत आहे"` → `"वातसारामध्ये आपले स्वागत आहे"`).


---

## Second Attempt — Chrome Remote Debugging Enabled

**Date:** 2026-12-28  
**Branch:** `feature/multilingual-support`  
**HEAD:** `ed711f5 hu`  
**Application URL (clean dev server):** `http://localhost:3001` *(port 3000 was held by an orphaned old `next dev` process `PID 40472` serving stale `.next` chunks; a clean dev server with a fresh `.next` cache was started on port 3001).*

### 1. Chrome Connection & Initial Diagnostic
- **Chrome connection:** **SUCCEEDED** (connected to user's live Chrome instance).
- **Initial port 3000 finding:** Existing tab on `http://localhost:3000` failed with 404s on `/_next/static/css/app/layout.css` and `/_next/static/chunks/*` due to orphaned process `PID 40472` serving a stale `.next` directory.
- **Clean port 3001 result:** `GET /login`, `layout.css`, `webpack.js`, `main-app.js`, `app-pages-internals.js`, `app/layout.js`, `app/login/page.js`, and fonts all returned **200 OK**.

### 2. Authentication Status
- **Unauthenticated session:** No Supabase auth session cookies/tokens were present in Chrome.
- **Demo Explorer:** Disabled with `"Demo viewer credentials are not configured in this environment."`
- **Protected routes:** Redirected cleanly to `/login?next=...` as expected.

### 3. Routes Browser-Tested (5 of 15 opened; 10 blocked by auth)
- **Opened & verified in browser:**
  1. `/login` (full `en` / `hi` / `mr` + tabs + Forgot Password + reload persistence + desktop/tablet/mobile)
  2. `/` → redirected cleanly to `/login?next=%2F`
  3. `/dashboard` → redirected cleanly to `/login?next=%2Fdashboard`
  4. `/animals` → redirected cleanly to `/login?next=%2Fanimals`
  5. `/settings` → redirected cleanly to `/login?next=%2Fsettings`
- **Not opened / blocked by auth (10):**
  - `/alerts` (redirect to `/recovery?tab=reminders`)
  - `/animals/[id]`
  - `/welfare`
  - `/reproductive-care`
  - `/calfcare`
  - `/recovery`
  - `/smart-shed`
  - `/traceability`
  - `/traceability/[batchId]`
  - `/reports`

### 4. Updated Coverage Matrix (`http://localhost:3001`)

| Area | English | Hindi | Marathi | Browser tested? | Result |
|---|---|---|---|---|---|
| `/login` (Sign In, Create Account, Forgot Password, LanguageSelector) | Pass | Pass | Pass | **Yes** | **Pass** |
| `/login` reload persistence (`localStorage['vatasara:language']` + `<html lang>`) | Pass | Pass | Pass | **Yes** | **Pass** |
| `/login` responsive (Desktop `1366×768`, Tablet `768×1024`, Mobile `390×844`) | Pass | Pass | Pass | **Yes** | **Pass** (zero overflow) |
| `/` unauthenticated redirect | Pass | N/A | N/A | **Yes** | **Pass** → `/login?next=%2F` |
| `/dashboard` unauthenticated redirect | Pass | N/A | N/A | **Yes** | **Pass** → `/login?next=%2Fdashboard` |
| `/animals` unauthenticated redirect | Pass | N/A | N/A | **Yes** | **Pass** → `/login?next=%2Fanimals` |
| `/settings` unauthenticated redirect | Pass | N/A | N/A | **Yes** | **Pass** → `/login?next=%2Fsettings` |
| Protected route interiors (`/dashboard`, `/animals`, `/animals/[id]`, `/welfare`, `/reproductive-care`, `/calfcare`, `/recovery`, `/smart-shed`, `/traceability`, `/traceability/[batchId]`, `/reports`, `/settings`) | Not tested | Not tested | Not tested | No | Blocked (no active auth session / demo creds) |

### 5. Live Language-Switching & Persistence Highlights (`/login`)
- **English (`en`):** `lang="en"`, `Vatasara – ReproCare 360`, `Ethical Dairy Welfare & Traceability Platform`, `combobox "Select language"`, `button "Show password"`.
- **Hindi (`hi`):** `lang="hi"`, `localStorage['vatasara:language']="hi"`, `वातसारा – रिप्रोकेयर 360`, `नैतिक डेयरी कल्याण और ट्रेसेबिलिटी प्लेटफ़ॉर्म`, `aria-label="भाषा चुनें"`, `button "पासवर्ड दिखाएं"`. Persisted across reload ✅.
- **Marathi (`mr`):** `lang="mr"`, `localStorage['vatasara:language']="mr"`, `वातसारा – रिप्रोकेयर 360`, `नैतिक डेअरी कल्याण आणि ट्रेसेबिलिटी प्लॅटफॉर्म`, `aria-label="भाषा निवडा"`, `button "पासवर्ड दाखवा"`. Persisted across reload ✅.
- **Return to English (`en`):** Reverted cleanly (`lang="en"`, `h1="Vatasara – ReproCare 360"`) ✅.

### 6. Responsive Layout Verification (`/login`)
- **Desktop `1366×768` (`en`, `hi`, `mr`):** `scrollWidth === clientWidth`; selector cleanly in upper-right corner, zero overlap/clipping.
- **Tablet `768×1024` (`mr`):** `768 === 768`; clean layout, zero overlap/clipping.
- **Mobile `390×844` (`en`, `hi`, `mr`):** `390 === 390`; selector sits cleanly above the brand header/card with comfortable spacing, zero overlap.

### 7. Console & Network Observations
- Zero application runtime JS errors.
- One initial React hydration warning caused by browser extension-injected `fdprocessedid` attributes (not an app defect).
- Minor 404: `GET /favicon.ico` → **404**.

### 8. Defects Observed (Second Attempt)

| ID | Route | Language | Viewport | Component | Issue | Classification | Severity |
|---|---|---|---|---|---|---|---|
| QA-02 | `/login` | All | All | Favicon | `GET /favicon.ico` returns 404 | Confirmed defect | **Low** |
| QA-03 | `/login` | `hi`, `mr` | All | Document `<title>` | Browser tab `<title>` remains English (`"Vatasara – ReproCare 360 \| Ethical Dairy Welfare Platform"`) | Confirmed defect | **Low** |
| QA-04 | `/login` | `mr` | All | Marathi copy | A few Marathi strings use Devanagari danda (`।`) instead of standard period (`.`) | Minor polish | **Low** |
| ENV-02 | Port `3000` | All | All | Local environment | Orphaned `next dev` process (`PID 40472`) on port `3000` served stale `.next` chunks | Environment limitation | **Info** (resolved on port `3001`) |

### 9. Screenshots Captured
- `/login` English Desktop `1366×768`: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\d7809e4d-404e-448b-b9e4-727dc851a984\.system_generated\steps\68\media_0.png`
- `/login` Hindi Desktop `1366×768`: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\d7809e4d-404e-448b-b9e4-727dc851a984\.system_generated\steps\106\media_0.png`
- `/login` Marathi Desktop `1366×768`: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\d7809e4d-404e-448b-b9e4-727dc851a984\.system_generated\steps\148\media_0.png`
- `/login` Marathi Tablet `768×1024`: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\d7809e4d-404e-448b-b9e4-727dc851a984\.system_generated\steps\180\media_0.png`
- `/login` Marathi Mobile `390×844`: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\d7809e4d-404e-448b-b9e4-727dc851a984\.system_generated\steps\188\media_0.png`
- Session recording: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\d7809e4d-404e-448b-b9e4-727dc851a984\recording.mp4`


---

## Third Attempt — Authenticated Browser QA

**Date:** 2026-12-28  
**Branch:** `feature/multilingual-support`  
**HEAD:** `ed711f5 hu`  
**Application URL:** `http://localhost:3000`  
**Backend API:** `http://127.0.0.1:8000/api/v1/*`  
**Mode:** Read-only browser QA audit (no application source files modified; not committed or pushed).

### 1. Authentication & Browser Connection Verification
- **Chrome DevTools connection:** **SUCCEEDED** (connected to existing authenticated Chrome tab `pageId=10`).
- **Active authenticated session:** **Verified active** (did not redirect to `/login`).
- **Signed-in account:** `BHOOMI SENGAR` (`sengar.bhoomi22@gmail.com`)
- **Active farm:** `Nandini Farm` (`Hodal`, `Loose Housing`, Role: `OWNER`)
- **Registered animal:** `Surbhi` (Tag `1234`, ID `0da3fd63-ce59-4acb-89b8-5a6552693eea`)
- **Asset & API health:** All CSS, JS, font assets, and backend API requests returned **`200 OK`**. The stale `.next` 404 issue seen on port `3000` in the second attempt did **not** occur in this session.
- **Browser restoration state:** Restored to English (`en`) on `http://localhost:3000/recovery` with desktop viewport emulation cleared.

### 2. Route-by-Route Browser Inspection (12 of 15 routes opened; 1 blocked by data; `/` not re-opened)

| Route | Browser tested? | Languages inspected | Key checks performed | Result |
|---|---|---|---|---|
| `/` | Not re-opened in auth pass | N/A | Verified unauthenticated redirect in Second Attempt | Skipped (prior pass OK) |
| `/alerts` | **Yes** | `hi` | Verified redirect to `/recovery?tab=reminders` with Reminders tab active and `lang="hi"` preserved | **Pass** |
| `/login` | Verified in Second Attempt | `en`, `hi`, `mr` | Full unauthenticated QA completed in Second Attempt | **Pass** (prior pass) |
| `/dashboard` | **Yes** | `en`, `hi`, `mr` | Reload persistence (`hi`, `mr`), mobile `390×844` + drawer | **Pass** (DEF-01, DEF-02, DEF-09) |
| `/animals` | **Yes** | `en`, `hi`, `mr` | Search filter (`9999` → empty state → cleared), Register Animal dialog (opened & cancelled), mobile `390×844` card layout | **Pass** (DEF-10, DEF-11) |
| `/animals/[id]` (`/animals/0da3fd63-ce59-4acb-89b8-5a6552693eea`) | **Yes** | `en`, `hi`, `mr` | Edit Profile & Report Death dialogs (cancelled), sidebar collapse/expand | **Pass** (DEF-03, DEF-04, DEF-08, DEF-11) |
| `/welfare` | **Yes** | `hi` | Rule versions, inspector field checks, calculate tier form | **Pass** (DEF-05, DEF-06) |
| `/reproductive-care` | **Yes** | `hi` | Breeding timeline & event form | **Pass** |
| `/calfcare` | **Yes** | `hi` | Farm Calves & `एनजीओ संगठन (3)` tab | **Pass** |
| `/recovery` | **Yes** | `hi`, `mr`, `en` | All 4 tabs, mobile `390×844` | **Pass** (DEF-10) |
| `/smart-shed` | **Yes** | `hi` | Upload prototype scope banner, summary counters, job lookup | **Pass** (DEF-07) |
| `/traceability` | **Yes** | `hi` | Empty cooperative state (`No cooperative membership`) | **Pass** |
| `/traceability/[batchId]` | **No** | — | **Blocked:** no cooperative membership or published batch link exists for `Nandini Farm` | Untested (missing test data) |
| `/reports` | **Yes** | `hi` | Composition chart (`गाय (मादा)`), recovery status, CSV exports | **Pass** |
| `/settings` | **Yes** | `hi`, `mr` | Profile, create/edit farm, memberships; viewports `1366×768`, `768×1024`, `390×844` | **Pass** (DEF-10) |

### 3. Updated Multilingual Coverage Matrix

| Area | English (`en`) | Hindi (`hi`) | Marathi (`mr`) | Browser tested? | Result |
|---|---|---|---|---|---|
| Shared layout (sidebar, topbar, breadcrumbs, footer) | Pass | Pass | Pass | **Yes** | Pass (DEF-08) |
| `/login` (Second Attempt) | Pass | Pass | Pass | **Yes** | Pass |
| `/dashboard` | Pass | Pass (DEF-01, DEF-02) | Pass (DEF-02) | **Yes** | Pass with defects |
| `/animals` | Pass | Pass (DEF-10) | Pass (DEF-11) | **Yes** | Pass with defects |
| `/animals/[id]` | Pass (DEF-03) | Pass (DEF-03, DEF-04) | Pass (DEF-03, DEF-04, DEF-11) | **Yes** | Pass with defects |
| `/welfare` | Not re-tested | Pass (DEF-05, DEF-06) | Not re-tested | **Yes** | Pass with defects |
| `/reproductive-care` | Not re-tested | Pass | Not re-tested | **Yes** | Pass |
| `/calfcare` | Not re-tested | Pass | Not re-tested | **Yes** | Pass |
| `/recovery` | Pass | Pass (DEF-10) | Pass | **Yes** | Pass with defects |
| `/smart-shed` | Not re-tested | Pass (DEF-07) | Not re-tested | **Yes** | Pass with defects |
| `/traceability` | Not re-tested | Pass (empty state) | Not re-tested | **Yes** | Pass |
| `/traceability/[batchId]` | Not tested | Not tested | Not tested | **No** | Blocked (no cooperative / published batch) |
| `/reports` | Not re-tested | Pass | Not re-tested | **Yes** | Pass |
| `/settings` | Not re-tested | Pass (DEF-10) | Pass | **Yes** | Pass with defects |
| `/alerts` redirect → `/recovery?tab=reminders` | Not re-tested | Pass | Not re-tested | **Yes** | Pass |
| Language reload persistence | N/A | Pass (`/dashboard`) | Pass (`/dashboard`) | **Yes** | Pass |
| Cross-route language persistence | Pass | Pass | Pass | **Yes** | Pass |

### 4. Language Switching & Dynamic Values
- Live switching via `LanguageSelector` updated `document.documentElement.lang`, brand (`Vatasara` / `वातसारा रिप्रोकेयर 360`), navigation, breadcrumbs, footer, and dynamic species/breed/sex/role/housing/status values (`गाय`, `गिर`, `मादी`, `मालक`, `मुक्त गोठा`).
- Reload persistence verified on `/dashboard` in both `hi` and `mr`.
- Cross-route persistence verified across module navigation and the `/alerts` redirect to `/recovery?tab=reminders`.

### 5. Functional Interactions Verified (Non-Destructive)
- `/animals`: Search filtering (`9999` → empty state → cleared) and opening/cancelling the Register Animal dialog.
- `/animals/[id]`: Opening/cancelling Edit Profile and Report Death dialogs; toggling sidebar collapse/expand.
- `/welfare`: Viewing rule versions, inspector field checks, and calculate tier form.
- `/calfcare`: Switching between Farm Calves and `एनजीओ संगठन (3)` tab.
- `/recovery`: Navigating across all 4 tabs.
- `/smart-shed`: Reviewing prototype scope banner, summary counters, and job lookup form.
- `/reports`: Viewing composition chart, recovery status, and CSV export controls.
- `/settings`: Viewing profile, create/edit farm sections, and memberships.
- No destructive mutations (create, edit, delete, transfer, death report) were submitted.

### 6. Responsive Layout Verification

| Route | Viewport | Overflow check (`scrollWidth <= clientWidth`) | Result |
|---|---|---|---|
| `/settings` | Desktop `1366×768` | `1368 <= 1368` | **Pass** (zero horizontal overflow) |
| `/settings` | Tablet `768×1024` | `760 <= 760` | **Pass** (zero horizontal overflow) |
| `/settings` | Mobile `390×844` | `390 <= 390` | **Pass** (zero horizontal overflow) |
| `/dashboard` | Mobile `390×844` | Zero overflow; drawer verified | **Pass** |
| `/animals` | Mobile `390×844` | Zero overflow; card layout verified | **Pass** |
| `/recovery` | Mobile `390×844` | Zero overflow | **Pass** |

> **Viewport note:** Chrome's native window minimum width clamped `resize_page(390, 844)` to `502px`; true `390×844` verification was performed using viewport emulation.

### 7. Console & Network Summary
- **App JS errors:** `0`
- **React hydration warnings:** `0`
- **HTTP 4xx/5xx API errors:** `0`
- **Non-app noise ignored:** React dev StrictMode `net::ERR_ABORTED` on initial mount (immediately followed by `200 OK`), browser extension logs, and CSP `eval` notice.

### 8. Confirmed Defect Register (Third Attempt: 11 Total — 0 Critical, 0 High, 5 Medium, 6 Low)

| ID | Severity | Route | Language | Description |
|---|---|---|---|---|
| **DEF-01** | **Medium** | `/dashboard` | `hi` | Herd panel heading renders Marathi **`कळप, सभी 1`** instead of Hindi (`झुंड` / `पशु समूह`). |
| **DEF-02** | **Medium** | `/dashboard` | `hi`, `mr` | Main header role badge renders raw **`भूमिका: OWNER`** instead of `स्वामी` / `मालक`. |
| **DEF-03** | **Low** | `/animals/[id]` | `en`, `hi`, `mr` | Double colon rendered: **`Tag:: 1234`**, **`टैग:: 1234`**, **`टॅग:: 1234`**. |
| **DEF-04** | **Medium** | `/animals/[id]` | `hi`, `mr` | DOB stat card renders English **`2 Dec`** (`2 Dec (अनु.)` / `2 Dec (अंदा.)`) instead of localized month/digits (`2 दिस॰` / `२ डिसें`). |
| **DEF-05** | **Medium** | `/welfare` | `hi` | Restricted action message shows raw English roles: **`प्रतिबंधित कार्रवाई: आवश्यक है inspector (आपकी फार्म भूमिका: owner).`** |
| **DEF-06** | **Low** | `/welfare` | `hi` | Rule version indicator lists render raw snake_case **`reproductive_health, calf_care`** and **`feeding, housing`**. |
| **DEF-07** | **Low** | `/smart-shed` | `hi` | Prototype scope banner renders raw uppercase **`STANDING, LYING, WALKING, INACTIVE, UNKNOWN, FEEDING, DRINKING`**. |
| **DEF-08** | **Medium** | Global shell | Desktop | Collapsed sidebar icon-only links lack accessible names (`aria-label` / tooltip). |
| **DEF-09** | **Low** | `/dashboard` | `en` | Herd legend renders lowercase **`act now (0)`** vs capitalized peers. |
| **DEF-10** | **Low** | `/animals`, `/settings`, `/recovery` | `hi`, `mr` | Translation polish/consistency: `पंजीकृत गाय और भैंस के लिए Nandini Farm.` word order; `/recovery` sidebar `स्वास्थ्य लाभ` vs tabs `रिकवरी`; `/settings` sidebar `सेटिंग` vs breadcrumb `सेटिंग्ज` in `hi`; Marathi mixes Devanagari and Latin digits. |
| **DEF-11** | **Low** | `/animals`, `/animals/[id]` | `mr` | Dialog close button `aria-label` stays English **`Close dialog`**. |

### 9. Remaining Untested Routes & Honest Coverage Summary
- **`/traceability/[batchId]`:** Not tested because `Nandini Farm` has no cooperative membership or published milk batch link.
- **`/` (authenticated redirect):** Not re-opened during this authenticated pass (unauthenticated redirect was verified in the Second Attempt).
- **Per-route language depth:** `/dashboard`, `/animals`, and `/animals/[id]` were verified across all three languages (`en`, `hi`, `mr`); `/recovery` across `hi`, `mr`, `en`; `/settings` across `hi`, `mr`; and `/welfare`, `/reproductive-care`, `/calfcare`, `/smart-shed`, `/traceability`, `/reports`, and `/alerts` in `hi` only.
- **Automated validation (from prior run on same HEAD `ed711f5 hu`):** `npx tsc --noEmit` (0), `npm run lint` (0, zero warnings/errors), `npm run build` (0, all 16 routes).

### 10. Screenshots & Evidence
- `/settings` mobile (`390×844`, `mr`): `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\fcf92f31-dcf4-4800-9ae2-bda8c84ea558\.system_generated\steps\220\media_0.png`
- `/dashboard` mobile (`390×844`, `mr`): `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\fcf92f31-dcf4-4800-9ae2-bda8c84ea558\.system_generated\steps\226\media_0.png`
- `/animals` mobile (`390×844`, `mr`): `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\fcf92f31-dcf4-4800-9ae2-bda8c84ea558\.system_generated\steps\236\media_0.png`
- Session recording: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\fcf92f31-dcf4-4800-9ae2-bda8c84ea558\recording.mp4`


---

## DEF-01 Fix Verification (Hindi Dashboard Herd Heading)

**Date:** 2026-12-28  
**Branch:** `feature/multilingual-support`  
**Status:** **Fixed & Verified** *(all other defects remain open; none marked fixed)*

### Root Cause
In `frontend/src/i18n/translations/hi.ts`, three keys in the `HerdStatusGrid` block contained the Marathi word **`कळप`** instead of the Hindi word **`झुंड`** (which is already used consistently elsewhere in `hi.ts` at lines 126 `herdStatus: "झुंड की स्थिति"` and 1161 `backToHerd: "झुंड में वापस जाएं"`).

### Files Modified
- `frontend/src/i18n/translations/hi.ts` (lines 207, 208, 215)

### Exact Correction
- `theHerd`: `"कळप"` → `"झुंड"`
- `theHerdAll`: `"कळप, सभी"` → `"झुंड, सभी"`
- `herdStatusGrid`: `"कळप स्थिति ग्रिड"` → `"झुंड स्थिति ग्रिड"`

English (`en.ts`), Marathi (`mr.ts`), `HerdStatusGrid`, and dynamic animal-count logic were not modified.

### Browser Verification (`http://localhost:3000/dashboard`, authenticated `Nandini Farm`, 1 animal)
- **English (`en`):** `lang="en"`, heading **`The herd, all 1`**, grid `aria-label="Herd status grid"`.
- **Hindi (`hi`):** `lang="hi"`, heading **`झुंड, सभी 1`** (updated immediately; `कळप` absent from page body), grid `aria-label="झुंड स्थिति ग्रिड"`. Persisted identically across full page reload.
- **Marathi (`mr`):** `lang="mr"`, heading **`कळप, सर्व 1`** (updated immediately), grid `aria-label="कळप स्थिती ग्रिड"`.
- **Console errors:** None.
- **Restored:** Returned to English (`en`).
- **Screenshot (Hindi `/dashboard`):** `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\015f426e-3942-4d72-9005-27ff284f20d1\.system_generated\steps\46\media_0.png`

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled)
- `git diff --check`: **Pass** (verified in Step 7 below)


---

## DEF-02 Fix Verification (Localize Header Role Badge)

**Date:** 2026-12-28
**Branch:** `feature/multilingual-support`
**Status:** **Fixed & Fully Browser-Verified** *(all other defects remain open; none marked fixed)*

### Root Cause
Two UI locations rendered the raw backend enum `selectedFarmRole` instead of calling the existing `formatRoleLabel()` helper from `frontend/src/i18n/dynamic-labels.ts`:
1. `frontend/src/app/dashboard/page.tsx` rendered `<Badge variant="success" className="uppercase">{t.dashboard.role} {selectedFarmRole}</Badge>`.
2. `frontend/src/components/layout/topbar.tsx` rendered `{selectedFarmRole}` inside the account dropdown menu badge (even though the farm selector in the same file already used `formatRoleLabel(m.membership_role, t)`).

### Files Modified
- `frontend/src/app/dashboard/page.tsx` (imported `formatRoleLabel`, replaced `{selectedFarmRole}` with `{formatRoleLabel(selectedFarmRole, t)}`, removed `uppercase` so English displays `Role: Owner`)
- `frontend/src/components/layout/topbar.tsx` (replaced `{selectedFarmRole}` with `{formatRoleLabel(selectedFarmRole, t)}`)

No dictionary changes were required — all 12 roles already existed in `en.ts`, `hi.ts`, and `mr.ts`. Underlying `selectedFarmRole` enum values used for authorization/permissions remain completely untouched.

### Roles Covered (via existing `formatRoleLabel`)
| Enum | English (`en`) | Hindi (`hi`) | Marathi (`mr`) |
|---|---|---|---|
| `owner` | `Owner` | `स्वामी` | `मालक` |
| `farmer` | `Farmer` | `किसान` | `शेतकरी` |
| `veterinarian` | `Veterinarian` | `पशु चिकित्सक` | `पशुवैद्य` |
| `inspector` | `Inspector` | `निरीक्षक` | `निरीक्षक` |
| `viewer` | `Viewer` | `दर्शक` | `प्रेक्षक` |
| `standard` | `Standard` | `मानक` | `मानक` |
| `platform_admin` | `Platform Admin` | `प्लेटफ़ॉर्म एडमिन` | `प्लॅटफॉर्म अ‍ॅडमिन` |
| `coop_admin` | `Cooperative Admin` | `सहकारी एडमिन` | `सहकारी प्रशासक` |
| `coop_analyst` | `Cooperative Analyst` | `सहकारी विश्लेषक` | `सहकारी विश्लेषक` |
| `coop_viewer` | `Cooperative Viewer` | `सहकारी दर्शक` | `सहकारी प्रेक्षक` |
| `ngo_admin` | `NGO Admin` | `NGO एडमिन` | `NGO प्रशासक` |
| `ngo_staff` | `NGO Staff` | `NGO कर्मचारी` | `NGO कर्मचारी` |
| Unknown role | Returned verbatim (safe fallback) | Returned verbatim | Returned verbatim |

### Browser Verification (`http://localhost:3000/dashboard`, authenticated `Nandini Farm`)
- **English (`en`) — Passed:** Dashboard header badge `Role: Owner`, sidebar role badge `Role: Owner`, farm selector `Nandini Farm (Owner)`, topbar account menu role badge `Owner`.
- **Hindi (`hi`, live switch before reload) — Passed:** Dashboard header badge `भूमिका: स्वामी` (no raw `OWNER`), sidebar role badge `भूमिका: स्वामी`, farm selector `Nandini Farm (स्वामी)`, topbar account menu role badge `स्वामी` (no raw `OWNER`), `localStorage["vatasara:language"] = "hi"`.
- **Reload persistence — Hindi (`hi`) — Passed:** Full page reload preserved `document.documentElement.lang = "hi"` and `localStorage["vatasara:language"] = "hi"`; dashboard header badge `भूमिका: स्वामी`, sidebar badge `भूमिका: स्वामी`, farm selector `Nandini Farm (स्वामी)`, topbar account menu badge `स्वामी` (no raw `OWNER`).
  - Screenshot (Hindi `/dashboard`): `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\212bdd25-0235-43bc-a7c3-983472437a0e\steps\93\media_0.png`
- **Marathi (`mr`, live switch & reload persistence) — Passed:** Live switch and full page reload preserved `document.documentElement.lang = "mr"` and `localStorage["vatasara:language"] = "mr"`; dashboard header badge `भूमिका: मालक`, sidebar badge `भूमिका: मालक`, farm selector `Nandini Farm (मालक)`, topbar account menu badge `मालक` (no raw `OWNER`).
  - Screenshot (Marathi `/dashboard`): `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\212bdd25-0235-43bc-a7c3-983472437a0e\steps\141\media_0.png`
- **English (`en`, restore confirmation) — Passed:** Dashboard header badge `Role: Owner`, sidebar badge `Role: Owner` (CSS uppercase `ROLE: OWNER`), farm selector `Nandini Farm (Owner)`, topbar account menu badge `Owner` (CSS uppercase `OWNER`).
- **Next.js dev server restart:** Stale `PID 15920` stopped gracefully, `.next` cleared, fresh `npm run dev` started on port `3000`; all JS/CSS chunks returned `200 OK` (only pre-existing `GET /favicon.ico` 404).
- **Session recording:** `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\212bdd25-0235-43bc-a7c3-983472437a0e\recording.mp4`

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled)
- `git diff --check`: **Pass** (verified below)


---

## DEF-03 Fix Verification (Double Colon in Animal Tag Label)

**Date:** 2026-12-29
**Branch:** `feature/multilingual-support`
**Status:** **Fixed & Fully Browser-Verified** *(all other defects remain open; none marked fixed)*

### Original Defect
On `/animals/[id]`, the animal identity metadata line displayed a double colon in all three languages:
- English: `Tag:: 1234`
- Hindi: `टैग:: 1234`
- Marathi: `टॅग:: 1234`

### Root Cause
All three translation dictionaries already include the trailing colon in `animalDetail.tag` (`en.ts:1186` `"Tag:"`, `hi.ts:1171` `"टैग:"`, `mr.ts:1171` `"टॅग:"`), matching the existing `animalDetail` convention used by `reportedDate`, `idLabel`, and `userIdLabel`. In `frontend/src/app/animals/[id]/page.tsx:436`, the JSX appended a second colon: `{t.animalDetail.tag}:{" "}`.

### Files Modified
- `frontend/src/app/animals/[id]/page.tsx` (line 436)

### Implementation Details
Removed the duplicate hardcoded colon in JSX:
- Before: `{t.animalDetail.tag}:{" "}`
- After: `{t.animalDetail.tag}{" "}`

No dictionary files, backend code, database schema, API logic, or dynamic tag values were modified.

### Browser Verification (`http://localhost:3000/animals/0da3fd63-ce59-4acb-89b8-5a6552693eea`, `Surbhi`, Tag `1234`, `Nandini Farm`)
- **English (`en`) — Passed:** Rendered `Cow · Gir · Female · Tag: 1234` (`lang="en"`, `localStorage["vatasara:language"]="en"`, `scrollWidth: 1536 / clientWidth: 1536`, zero overflow, zero clipped text).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\20c4182b-02e2-4309-852f-604fda824745\steps\38\media_0.png`
- **Hindi (`hi`, live switch & reload persistence) — Passed:** Live switch and full page reload both rendered `गाय · गिर · मादा · टैग: 1234` (`lang="hi"`, `localStorage["vatasara:language"]="hi"`, `scrollWidth: 1536 / clientWidth: 1536`, zero overflow, zero clipped text).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\20c4182b-02e2-4309-852f-604fda824745\steps\66\media_0.png`
- **Marathi (`mr`, live switch & reload persistence) — Passed:** Live switch and full page reload both rendered `गाय · गिर · मादा · टॅग: 1234` (`lang="mr"`, `localStorage["vatasara:language"]="mr"`, `scrollWidth: 1536 / clientWidth: 1536`, zero overflow, zero clipped text).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\20c4182b-02e2-4309-852f-604fda824745\steps\94\media_0.png`
- **English (`en`) restoration — Passed:** Restored via `LanguageSelector`; rendered `Cow · Gir · Female · Tag: 1234`.
- **Console errors:** None (`0` errors).
- **Session recording:** `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\20c4182b-02e2-4309-852f-604fda824745\recording.mp4`

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npx eslint .`: **Exit 1** (reported 1,132 problems — 256 errors, 876 warnings — exclusively inside generated `.next/` build artifacts and `next-env.d.ts`, which are not excluded in ESLint config)
- `npx eslint src`: **Pass** (`ESLINT_SRC_EXIT:0`, zero errors/warnings)
- `npm run lint`: **Pass** (`NPM_LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled after gracefully stopping `PID 44364`; `.next` cleared and dev server restarted afterwards)
- `git diff --check`: **Pass** (verified in final Git check below)


---

## DEF-04 — Animal DOB Date Localization

**Date:** 2026-12-29
**Branch:** `feature/multilingual-support`
**Status:** **Fixed & Fully Browser-Verified** *(all other defects remain open; none marked fixed)*

### Root Cause
On `/animals/[id]`, `frontend/src/app/animals/[id]/page.tsx` called `formatShortDate(animal.dob)` without passing the active `locale` from `useLanguage()`, causing it to fall back to the default `"en-IN"` locale in Hindi and Marathi. Meanwhile, `frontend/src/app/animals/page.tsx` already passed `locale` to `formatShortDate(animal.dob, locale)`.

### Files Modified
- `frontend/src/app/animals/[id]/page.tsx` (imported `useLanguage` from `@/i18n`, destructured `const { locale } = useLanguage();`, and changed `formatShortDate(animal.dob)` → `formatShortDate(animal.dob, locale)`)

No backend code, database schema, API contracts, dictionary files, or dependencies were modified.

### Actual DOB Data Type & Timezone-Safety Approach
- **API value verified (`GET /api/v1/animals/0da3fd63-ce59-4acb-89b8-5a6552693eea`):** `"dob": "2026-12-02"` (date-only `YYYY-MM-DD` string, `"dob_is_estimated": true`).
- **Browser timezone:** `Asia/Calcutta`.
- **Timezone safety:** Reused existing `formatShortDate(raw, locale)` in `frontend/src/lib/today-tasks.ts`, whose `parseDateValue()` matches `/^(\d{4})-(\d{2})-(\d{2})$/` and constructs `new Date(year, month - 1, day)` in local calendar time instead of parsing as UTC midnight. This preserves the exact calendar date (`2 Dec` / `2 दिस॰` / `२ डिसें`) with zero one-day shift across all three locales.

### Browser Verification (`http://localhost:3000/animals/0da3fd63-ce59-4acb-89b8-5a6552693eea`, `Surbhi`, Tag `1234`)
- **English (`en`, `en-IN`) — Passed:** Rendered `DATE OF BIRTH` / **`2 Dec(est.)`** (`lang="en"`, `localStorage["vatasara:language"]="en"`, `scrollWidth: 1536 / clientWidth: 1536`, DOB card `295 / 295`, zero overflow).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\0fae24da-04f7-4504-9944-4dfc899cb46a\steps\16\media_0.png`
- **Hindi (`hi`, `hi-IN`, live switch & reload persistence) — Passed:** Live switch `en` → `hi` (recheck on freshly loaded bundle) and reload persistence both rendered `जन्म तिथि` / **`2 दिस॰(अनु.)`** (`lang="hi"`, `localStorage["vatasara:language"]="hi"`, zero overflow). *(Note: The very first `en` → `hi` check before reloading the edited bundle briefly showed stale `2 Dec`; a transient backend timeout on the first reload resolved immediately on Retry; subsequent `en` → `hi` → `en` live switch updated immediately without reload.)*
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\0fae24da-04f7-4504-9944-4dfc899cb46a\steps\67\media_0.png`
- **Marathi (`mr`, `mr-IN`, live switch & reload persistence) — Passed:** Live switch `hi` → `mr` and full page reload both rendered `जन्मतारीख` / **`२ डिसें(अंदा.)`** (`lang="mr"`, `localStorage["vatasara:language"]="mr"`, zero overflow).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\0fae24da-04f7-4504-9944-4dfc899cb46a\steps\82\media_0.png`
- **English (`en`) restoration — Passed:** Live switch back to English rendered `DATE OF BIRTH` / **`2 Dec(est.)`**.
- **Console errors & layout:** `0` app errors on all successful loads (only browser extension warnings and CSP `eval` notice); zero horizontal overflow or clipping.
- **Session recordings:** `recording.mp4`, `recording_2.mp4`, and `recording_3.mp4` under `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\0fae24da-04f7-4504-9944-4dfc899cb46a\`.

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled after gracefully stopping `PID 40912`; `.next` cleared and `npm run dev` restarted afterwards)
- `git diff --check`: **Pass** (verified in final Git check below)


---

## DEF-05 — Welfare Restricted-Action Role Localization

**Date:** 2026-12-29
**Branch:** `feature/multilingual-support`
**Status:** **Fixed & Fully Browser-Verified** *(all other defects remain open; none marked fixed)*

### Root Cause
The shared `PermissionNotice` component (`frontend/src/components/shared/state-views.tsx`) rendered `requiredRole` and `currentRole` verbatim without passing them through the existing `formatRoleLabel()` helper from `frontend/src/i18n/dynamic-labels.ts`. In `frontend/src/app/welfare/page.tsx`, both `PermissionNotice` call sites also passed raw English strings (`"owner or veterinarian"` and `"inspector"`) alongside raw `selectedFarmRole`.

### Affected Locations & Role Identifiers
- `frontend/src/components/shared/state-views.tsx` — `PermissionNotice` (shared component)
- `frontend/src/app/welfare/page.tsx`:
  - Line 245 (Calculate Tier card): `requiredRole="owner or veterinarian"`, `currentRole={selectedFarmRole}`
  - Line 348 (Inspector Field Checks card): `requiredRole="inspector"`, `currentRole={selectedFarmRole}`
- Role identifiers handled via existing `formatRoleLabel(role, t)`: `owner`, `veterinarian`, `inspector`, plus all other 9 roles supported by `formatRoleLabel()` with safe verbatim fallback for unknown or already-localized strings (preserving compatibility with `settings/page.tsx`).

### Files Modified
- `frontend/src/components/shared/state-views.tsx` (imported `formatRoleLabel`; wrapped `requiredRole` and `currentRole` in `formatRoleLabel(..., t)`)
- `frontend/src/app/welfare/page.tsx` (imported `formatRoleLabel`; localized both `PermissionNotice` call sites using `formatRoleLabel("owner", t) + " " + t.welfare.or + " " + formatRoleLabel("veterinarian", t)` and `formatRoleLabel("inspector", t)`)
- `frontend/src/i18n/types.ts` (added `or: string;` under `welfare`)
- `frontend/src/i18n/translations/en.ts` (added `or: "or",` under `welfare`)
- `frontend/src/i18n/translations/hi.ts` (added `or: "या",` under `welfare`)
- `frontend/src/i18n/translations/mr.ts` (added `or: "किंवा",` under `welfare`)

No permission checks, authorization logic, backend code, database schema, API contracts, or unrelated components were modified.

### Browser Verification (`http://localhost:3000/welfare`, `Nandini Farm`, role `owner`)
- **English (`en`) — Passed:** **`Restricted action: requires Inspector (your farm role: Owner).`** (`lang="en"`, `localStorage["vatasara:language"]="en"`, `scrollWidth: 1528 / clientWidth: 1528`, zero overflow).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\fd2d89a9-460e-4370-af60-31b68ac96b5d\steps\24\media_0.png`
- **Hindi (`hi`, live switch & reload persistence) — Passed:** Live switch and full page reload both rendered **`प्रतिबंधित कार्रवाई: आवश्यक है निरीक्षक (आपकी फार्म भूमिका: स्वामी).`** (`lang="hi"`, `localStorage["vatasara:language"]="hi"`, raw `inspector`/`owner` absent from page body, zero overflow).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\fd2d89a9-460e-4370-af60-31b68ac96b5d\steps\48\media_0.png`
- **Marathi (`mr`, live switch & reload persistence) — Passed:** Live switch and full page reload both rendered **`प्रतिबंधित क्रिया: आवश्यक आहे निरीक्षक (तुमची फार्म भूमिका: मालक).`** (`lang="mr"`, `localStorage["vatasara:language"]="mr"`, raw `inspector`/`owner` absent from page body, zero overflow).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\fd2d89a9-460e-4370-af60-31b68ac96b5d\steps\72\media_0.png`
- **English (`en`) restoration — Passed:** Reverted to **`Restricted action: requires Inspector (your farm role: Owner).`**.
- **Authorization regression — Passed:** Calculate Farm Welfare Tier form remained visible and intact for `owner` in all 3 languages (`formCount === 1`); Inspector Field Check form remained hidden from `owner` in all 3 languages.
- **Unverified case / limitation:** The restricted Calculate Tier message (`Owner or Veterinarian`) could not be rendered live using the `owner` account because `owner` is authorized to calculate tiers; it is verified at code/type level and uses the exact same `formatRoleLabel()` helper and `t.welfare.or` key.
- **Console errors:** `0` console errors (only browser extension warnings and pre-existing form-field label accessibility notices).
- **Session recording:** `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\fd2d89a9-460e-4370-af60-31b68ac96b5d\recording.mp4`

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled after gracefully stopping `PID 8732`; `.next` cleared and `npm run dev` restarted afterwards)
- `git diff --check`: **Pass** (verified in final Git check below)


---

## DEF-06 — Welfare Indicator Localization

**Date:** 2026-12-29
**Branch:** `feature/multilingual-support`
**Status:** **Fixed & Fully Browser-Verified** *(all other defects remain open; none marked fixed)*

### Root Cause
In `frontend/src/app/welfare/page.tsx` (Rule Versions card), the active and deferred principle arrays returned by the backend API (`r.active_principles` and `r.deferred_principles`) were joined and rendered directly as raw snake_case strings (`r.active_principles.join(", ")` and `r.deferred_principles.join(", ")`).

### Affected Pages, Components & Raw Identifiers
- **Page / Component:** `frontend/src/app/welfare/page.tsx` — **Welfare Rule Versions (Admin)** card.
- **Data source:** `GET /api/v1/welfare-rule-versions?limit=20&offset=0` (database/API rule-version records: `SAHYADRI-RULE-V1`, `GODAVARI-RULE-V1`, `DEMO-RULE-V1`).
- **Raw identifiers observed in API response:**
  - `active_principles`: `["reproductive_health", "calf_care"]`
  - `deferred_principles`: `["feeding", "housing"]`
  - Also supported for type completeness from `WelfarePrincipleKey` (`frontend/src/types/index.ts`): `"housing_comfort"`.

### Files Modified
- `frontend/src/i18n/types.ts` (added `principleReproductiveHealth`, `principleFeeding`, `principleHousing`, `principleHousingComfort` under `welfare`)
- `frontend/src/i18n/translations/en.ts` (added matching English labels under `welfare`)
- `frontend/src/i18n/translations/hi.ts` (added matching Hindi labels under `welfare`)
- `frontend/src/i18n/translations/mr.ts` (added matching Marathi labels under `welfare`)
- `frontend/src/i18n/dynamic-labels.ts` (added `formatWelfarePrincipleLabel(principle, t)` with safe fallback `principle.replace(/_/g, " ")` for unknown identifiers)
- `frontend/src/i18n/index.ts` (re-exported `formatWelfarePrincipleLabel`)
- `frontend/src/app/welfare/page.tsx` (mapped `r.active_principles` and `r.deferred_principles` through `formatWelfarePrincipleLabel(p, t)`)

### Translation Keys Reused & Added
| Raw Identifier | Translation Key | English (`en`) | Hindi (`hi`) | Marathi (`mr`) |
| --- | --- | --- | --- | --- |
| `reproductive_health` | `t.welfare.principleReproductiveHealth` *(added)* | `Reproductive Health` | `प्रजनन स्वास्थ्य` | `प्रजनन आरोग्य` |
| `calf_care` | `t.nav.calfCare` *(reused)* | `Calf Care` | `बछड़ा देखभाल` | `वासराची काळजी` |
| `feeding` | `t.welfare.principleFeeding` *(added)* | `Feeding` | `आहार` | `आहार` |
| `housing` | `t.welfare.principleHousing` *(added)* | `Housing` | `आवास` | `निवास` |
| `housing_comfort` | `t.welfare.principleHousingComfort` *(added)* | `Housing Comfort` | `आवास सुविधा` | `निवास सुविधा` |
| Unknown identifier | Safe fallback | `principle.replace(/_/g, " ")` | `principle.replace(/_/g, " ")` | `principle.replace(/_/g, " ")` |

### Internal Identifier & Scoring Integrity
- All underlying API responses (`active_principles`, `deferred_principles`), database fields, welfare rule-version payloads, scoring calculations, cutoffs, and authorization checks remain completely unchanged.
- Localization is applied solely at presentation time via `formatWelfarePrincipleLabel(p, t)`.

### Browser Verification (`http://localhost:3000/welfare`, `Nandini Farm`, role `owner`)
- **API payload verification:** `GET http://127.0.0.1:8000/api/v1/welfare-rule-versions?limit=20&offset=0` (`200 OK`) confirmed all 3 rules (`SAHYADRI-RULE-V1`, `GODAVARI-RULE-V1`, `DEMO-RULE-V1`) still return raw `["reproductive_health", "calf_care"]` and `["feeding", "housing"]`.
- **English (`en`) — Passed:** Rendered **`Active: Reproductive Health, Calf Care · Deferred: Feeding, Housing`** (`lang="en"`, `localStorage["vatasara:language"]="en"`, zero raw snake_case).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\67fd92a5-0d9b-4af1-9503-7e8397e213a4\steps\31\media_0.png`
- **Hindi (`hi`, live switch & reload persistence) — Passed:** Live switch and full page reload both rendered **`सक्रिय: प्रजनन स्वास्थ्य, बछड़ा देखभाल · स्थगित: आहार, आवास`** (`lang="hi"`, `localStorage["vatasara:language"]="hi"`, zero raw snake_case).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\67fd92a5-0d9b-4af1-9503-7e8397e213a4\steps\53\media_0.png`
- **Marathi (`mr`, live switch & reload persistence) — Passed:** Live switch and full page reload both rendered **`सक्रिय: प्रजनन आरोग्य, वासराची काळजी · स्थगित: आहार, निवास`** (`lang="mr"`, `localStorage["vatasara:language"]="mr"`, zero raw snake_case).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\67fd92a5-0d9b-4af1-9503-7e8397e213a4\steps\75\media_0.png`
- **Live switch restoration (`mr` → `en`) — Passed:** Reverted immediately to `Active: Reproductive Health, Calf Care · Deferred: Feeding, Housing`.
- **Overflow & responsive layout — Passed:**
  - Desktop `en`, `hi`, `mr`: `scrollWidth: 1528 <= clientWidth: 1528` (`overflow: false`).
  - Mobile `390×844` (`mr`): `scrollWidth: 390 <= clientWidth: 390` (`overflow: false`).
  - Mobile screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\67fd92a5-0d9b-4af1-9503-7e8397e213a4\steps\82\media_0.png`
- **Functional & DEF-05 regression — Passed:** Calculate Farm Welfare Tier form remained visible and intact; Inspector Field Checks card continued displaying the localized DEF-05 `PermissionNotice` across `en`/`hi`/`mr`.
- **Console errors:** `0` app errors on current page (pre-existing browser extension warnings, CSP `eval` notice, and form-label accessibility notices observed separately).

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly before starting fresh `npm run dev`)
- `git diff --check`: **Pass** (verified in final Git check below)


---

## DEF-07 — Smart Shed Behaviour Label Localization

**Date:** 2026-12-29
**Branch:** `feature/multilingual-support`
**Status:** **Fixed & Browser-Verified (scope alert banner)** *(completed-job Observed segments & Behaviour breakdown sections could not be live-tested due to zero completed video jobs for `Nandini Farm`; all other defects remain open)*

### Original Defect & Severity
- **Severity:** Low
- **Defect:** On `/smart-shed`, raw uppercase animal behaviour enum identifiers (`STANDING`, `LYING`, `WALKING`, `INACTIVE`, `UNKNOWN`, `FEEDING`, `DRINKING`) were rendered directly in the UI in Hindi and Marathi instead of localized, human-readable labels.

### Root Cause
In `frontend/src/app/smart-shed/page.tsx`, the 7 behaviour enum values defined in `frontend/src/types/api.ts` were rendered directly without a presentation-layer localization formatter:
1. Scope alert banner (lines 486–491): all 7 enum names hardcoded in uppercase inside `<code>` tags.
2. Observed segments list (line 971): raw `{seg.behavior}`.
3. Behaviour breakdown bars (line 1008): raw `{label}` from `SUPPORTED_BEHAVIORS`.
4. Unavailable behaviour badges (line 1024): raw `{label}` from `UNAVAILABLE_BEHAVIORS`.

### Complete Behaviour Enum List & Translations
| Raw Enum | Translation Key (`smartShed.*`) | English (`en`) | Hindi (`hi`) | Marathi (`mr`) |
| --- | --- | --- | --- | --- |
| `STANDING` | `behaviorStanding` *(added)* | `Standing` | `खड़ा होना` | `उभे राहणे` |
| `LYING` | `behaviorLying` *(added)* | `Lying` | `लेटना` | `पडून राहणे` |
| `WALKING` | `behaviorWalking` *(added)* | `Walking` | `चलना` | `चालणे` |
| `INACTIVE` | `behaviorInactive` *(added)* | `Inactive` | `निष्क्रिय` | `निष्क्रिय` |
| `UNKNOWN` | `behaviorUnknown` *(added)* | `Unknown` | `अज्ञात` | `अज्ञात` |
| `FEEDING` | `behaviorFeeding` *(added)* | `Feeding` | `चारा खाना` | `चारा खाणे` |
| `DRINKING` | `behaviorDrinking` *(added)* | `Drinking` | `पानी पीना` | `पाणी पिणे` |
| Unknown enum | Safe fallback | Title-cased words (`replace(/_/g, " ")`) | Title-cased words | Title-cased words |

### Files Modified
- `frontend/src/i18n/types.ts` (added 7 `behavior*` keys under `smartShed`)
- `frontend/src/i18n/translations/en.ts` (added English labels)
- `frontend/src/i18n/translations/hi.ts` (added Hindi labels)
- `frontend/src/i18n/translations/mr.ts` (added Marathi labels)
- `frontend/src/i18n/dynamic-labels.ts` (added `formatBehaviorLabel(behavior, t)` with safe fallback)
- `frontend/src/i18n/index.ts` (re-exported `formatBehaviorLabel`)
- `frontend/src/app/smart-shed/page.tsx` (imported `formatBehaviorLabel` and applied it at all 4 rendering locations)

Internal API/database enum values, detection logic, classification pipeline, and scoring rules remain completely untouched.

### Browser Verification (`http://localhost:3000/smart-shed`, `Nandini Farm`, role `OWNER`)
- **English (`en`) — Passed:** Scope alert rendered `Supported states: Standing, Lying, Walking, Inactive, and Unknown. Feeding and Drinking remain UNAVAILABLE without a validated classifier.` (`lang="en"`, `localStorage["vatasara:language"]="en"`, 0 raw uppercase enums).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\63f5db06-4feb-485a-9150-aa9ceae90ea1\steps\18\media_0.png`
- **Hindi (`hi`, live switch & reload persistence) — Passed:** Live switch and full page reload both rendered `समर्थित स्थितियाँ: खड़ा होना, लेटना, चलना, निष्क्रिय, और अज्ञात. चारा खाना और पानी पीना मान्य क्लासिफायर के बिना अनुपलब्ध रहती हैं।` (`lang="hi"`, `localStorage["vatasara:language"]="hi"`, 0 raw uppercase enums).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\63f5db06-4feb-485a-9150-aa9ceae90ea1\steps\42\media_0.png`
- **Marathi (`mr`, live switch & reload persistence) — Passed:** Live switch and full page reload both rendered `समर्थित स्थिती: उभे राहणे, पडून राहणे, चालणे, निष्क्रिय, आणि अज्ञात. चारा खाणे आणि पाणी पिणे मान्य क्लासिफायरशिवाय अनुपलब्ध राहतात।` (`lang="mr"`, `localStorage["vatasara:language"]="mr"`, 0 raw uppercase enums).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\63f5db06-4feb-485a-9150-aa9ceae90ea1\steps\66\media_0.png`
- **Live switch restoration (`mr` → `en`) — Passed:** Reverted immediately to English labels.
- **Responsive layout — Passed:** Desktop `1536 <= 1536` (`en`, `hi`, `mr`) and Mobile `390×844` (`390 <= 390`, zero overflow).
  - Mobile screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\63f5db06-4feb-485a-9150-aa9ceae90ea1\steps\87\media_0.png`
- **Console & network — Passed:** `0` app JS errors, `0` API 4xx/5xx responses (`GET /api/v1/auth/me` → `200`, `GET /api/v1/smart-shed/analytics/welfare?...` → `200`; pre-existing extension warnings, CSP `eval` notice, and form-label issue noted separately).
- **Session recording:** `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\63f5db06-4feb-485a-9150-aa9ceae90ea1\recording.mp4`
- **Limitation:** `Nandini Farm` currently has `0` completed video jobs (`VIDEOS: 0`, `TEMP TRACKS: 0`), so the **Observed segments** and **Behaviour breakdown** sections could not be live-tested; both use the exact same `formatBehaviorLabel()` helper.

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly after gracefully stopping `PID 38156`; `.next` cleared and `npm run dev` restarted afterwards)
- `git diff --check`: **Pass** (verified in final Git check below)


---

## DEF-08 — Sidebar Accessibility Labels

**Date:** 2026-12-29
**Branch:** `feature/multilingual-support`
**Status:** **Fixed & Fully Browser-Verified** *(all other defects remain open; none marked fixed)*

### Defect Description & Severity
- **Severity:** Medium
- **Affected area:** Global application shell — desktop sidebar (`frontend/src/components/layout/sidebar.tsx`), collapsed state.
- **Defect:** When the desktop sidebar is collapsed (`collapsed && !isMobile`), visible text labels are hidden and icons carry `aria-hidden="true"`, leaving all 12 interactive sidebar links/buttons without accessible names. Additionally, the collapsed Settings link and Sign out button lacked tooltips.

### Root Cause
In `frontend/src/components/layout/sidebar.tsx`, conditional rendering unmounted the text `<span>` inside each navigation link/button when `collapsed && !isMobile` without providing an `aria-label` fallback, and the footer links/buttons lacked `Tooltip` wrappers.

### Files Modified
- `frontend/src/components/layout/sidebar.tsx` (+60/−32 lines)

No dictionary changes, routing changes, permission changes, or visual redesigns were made. All labels reuse existing `t.brand.name`, `t.nav.*`, and `t.auth.signOut` keys.

### Implementation Details
- Added `aria-label={collapsed && !isMobile ? label : undefined}` to all 12 interactive elements in the desktop sidebar (brand link, 4 Daily Ops links, 5 Operations links, Settings link, and Sign out button).
- When expanded (desktop or mobile), `aria-label` is omitted so visible text provides the accessible name cleanly without duplicate announcements.
- Wrapped the collapsed desktop Settings link and Sign out button in the same `Tooltip` component pattern used by the main navigation groups.

### Navigation Entries Covered & Verified `aria-label` Values (Collapsed Desktop `<aside>`, 12/12)
| # | Element | Route | English (`en`) | Hindi (`hi`) | Marathi (`mr`) |
| --- | --- | --- | --- | --- | --- |
| 0 | `<a>` | `/dashboard` | `Vatasara` | `वातसारा` | `वातसारा` |
| 1 | `<a>` | `/dashboard` | `Today` | `आज` | `आज` |
| 2 | `<a>` | `/welfare` | `Welfare` | `कल्याण` | `कल्याण` |
| 3 | `<a>` | `/reproductive-care` | `Breeding` | `प्रजनन` | `प्रजनन` |
| 4 | `<a>` | `/calfcare` | `Calf Care` | `बछड़ा देखभाल` | `वासराची काळजी` |
| 5 | `<a>` | `/animals` | `Animals` | `पशु` | `जनावरे` |
| 6 | `<a>` | `/recovery` | `Recovery` | `स्वास्थ्य लाभ` | `आरोग्य लाभ` |
| 7 | `<a>` | `/smart-shed` | `Smart Shed` | `स्मार्ट शेड` | `स्मार्ट शेड` |
| 8 | `<a>` | `/traceability` | `Traceability` | `ट्रेसेबिलिटी` | `ट्रेसेबिलिटी` |
| 9 | `<a>` | `/reports` | `Reports` | `रिपोर्ट` | `अहवाल` |
| 10 | `<a>` | `/settings` | `Settings` | `सेटिंग` | `सेटिंग्ज` |
| 11 | `<button>` | — | `Sign out` | `साइन आउट करें` | `साइन आउट करा` |

### Browser Verification (`http://localhost:3000/dashboard`, desktop `1536×720`)
- **English (`en`) — Passed:** All 12 collapsed links/buttons exposed meaningful English `aria-label`s (`0` missing/empty). Expanded sidebar rendered visible text with `aria-label: null` (no duplicates).
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\46ac8f53-a3b7-45c4-be28-fdf6767165d2\steps\24\media_0.png`
- **Hindi (`hi`, live switch & reload persistence) — Passed:** Live switch updated all 12 `aria-label`s immediately; full page reload persisted `lang="hi"` and `localStorage["vatasara:language"]="hi"`, with all 12 Hindi `aria-label`s intact after collapsing.
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\46ac8f53-a3b7-45c4-be28-fdf6767165d2\steps\90\media_0.png`
- **Marathi (`mr`, live switch & reload persistence) — Passed:** Live switch updated all 12 `aria-label`s immediately; full page reload persisted `lang="mr"` and `localStorage["vatasara:language"]="mr"`, with all 12 Marathi `aria-label`s intact after collapsing.
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\46ac8f53-a3b7-45c4-be28-fdf6767165d2\steps\117\media_0.png`
- **Keyboard accessibility — Passed:** Tab moved cleanly across collapsed links (`Vatasara` → `Today` → `Welfare`) with visible `:focus-visible` double-ring indicator and exited `<aside>` cleanly from `Sign out` to the header toggle button (no trap).
- **Navigation regression — Passed:** Clicking collapsed `/animals` link (`aria-label="जनावरे"`) navigated to `/animals` and set `aria-current="page"`.
- **Console errors:** `0` app errors (only benign browser extension warnings).
- **Session recording:** `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\46ac8f53-a3b7-45c4-be28-fdf6767165d2\recording.mp4`
- **Known limitation:** The desktop sidebar collapse state itself resets to expanded (`aria-expanded="true"`) on full page reload (in-memory React state, outside DEF-08 scope).

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly after gracefully stopping `PID 5468`; `.next` cleared and `npm run dev` restarted afterwards)
- `git diff --check`: **Pass** (verified in final Git check below)


---

## DEF-09 — Dashboard Legend Label Capitalization

**Date:** 2026-12-29
**Branch:** `feature/multilingual-support`
**Status:** **Fixed & Browser-Verified** *(all 3 languages + live switching + reload persistence verified; final `mr` → `en` restore step interrupted by browser subagent quota limit; DEF-10+ remain open)*

### Original Observation & Severity
- **Severity:** Low
- **Route:** `/dashboard`
- **Defect:** In English, the Herd Status Grid legend rendered lowercase **`act now (0)`**, inconsistent with sibling sentence-case legend labels (`Task due`, `Fine`, `Inactive farm`).

### Root Cause
In `frontend/src/i18n/translations/en.ts:154`, the `dashboard.actNow` key was defined in lowercase as `"act now"`, while the other three legend keys rendered by `HerdStatusGrid` (`frontend/src/components/dashboard/herd-status-grid.tsx`) use sentence case (`taskDue: "Task due"`, `fine: "Fine"`, `inactiveFarm: "Inactive farm"`).

### Files Modified
- `frontend/src/i18n/translations/en.ts` (line 154: `actNow: "act now"` → `actNow: "Act now"`)

Hindi (`hi.ts:154`: `"अभी कार्य करें"`) and Marathi (`mr.ts:154`: `"आता कृती करा"`) dictionary values, `HerdStatusGrid` component logic, status enums, and dynamic count calculations were untouched.

### Browser Verification (`http://localhost:3000/dashboard`, `Nandini Farm`, desktop `1528px`)
- **English (`en`) — Passed:**
  - `document.documentElement.lang`: `"en"`, `localStorage["vatasara:language"]`: `"en"`
  - Legend labels & counts: **`Act now (0)`**, **`Task due (0)`**, **`Fine (1)`**, **`Inactive farm (0)`** (sentence-case consistency confirmed; no lowercase `act now (0)`).
  - Overflow: `scrollWidth: 1528 <= clientWidth: 1528` (`noOverflow: true`); every legend item `scrollWidth === clientWidth`.
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\4a38c69a-272a-4947-bb9d-49641a0aa56f\steps\30\media_0.png`
- **Hindi (`hi`, live switch & reload persistence) — Passed:**
  - Live switch via `LanguageSelector` updated immediately; after full reload, `lang: "hi"` and `localStorage["vatasara:language"]: "hi"` persisted.
  - Legend labels & counts: **`अभी कार्य करें (0)`**, **`कार्य देय (0)`**, **`ठीक है (1)`**, **`निष्क्रिय फार्म (0)`** (counts identical).
  - Overflow: `scrollWidth: 1528 <= clientWidth: 1528` (`noOverflow: true`); every legend item `scrollWidth === clientWidth`.
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\4a38c69a-272a-4947-bb9d-49641a0aa56f\steps\54\media_0.png`
- **Marathi (`mr`, live switch & reload persistence) — Passed:**
  - Live switch via `LanguageSelector` updated immediately; after full reload, `lang: "mr"` and `localStorage["vatasara:language"]: "mr"` persisted.
  - Legend labels & counts: **`आता कृती करा (0)`**, **`कार्य देय (0)`**, **`ठीक आहे (1)`**, **`निष्क्रिय फार्म (0)`** (counts identical).
  - Overflow: `scrollWidth: 1528 <= clientWidth: 1528` (`noOverflow: true`); every legend item `scrollWidth === clientWidth`.
  - Screenshot: `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\4a38c69a-272a-4947-bb9d-49641a0aa56f\steps\78\media_0.png`
- **Console / network note:** One pre-existing `404` resource error observed during initial cache-bypassing reload (likely `/favicon.ico`); no app errors occurred during switching or reloads.
- **Session recording:** `C:\Users\Bhoomi Sengar\.gemini\antigravity\brain\4a38c69a-272a-4947-bb9d-49641a0aa56f\recording.mp4`
- **Limitation:** The final `mr` → `en` restore click and final explicit console-check call did not run because the browser subagent hit `RESOURCE_EXHAUSTED (code 429)` right after taking the Marathi screenshot. Additionally, the current farm has `0` animals in `act_now`, `due`, and `inactive` states (`Fine (1)` only).

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly)
- `git diff --check`: **Pass** (verified in final Git check below)


---

## DEF-10 — Hindi and Marathi Wording and Digit Consistency

**Date:** 2026-12-29
**Branch:** `feature/multilingual-support`
**Status:** **Implemented & Build-Validated (Live Browser QA Deferred)** *(DEF-11+ remain open)*

### Original Defect Description & Severity
- **Severity:** Low
- **Routes:** `/animals`, `/settings`, `/recovery`
- **Languages:** Hindi (`hi`), Marathi (`mr`)
- **Defect:** Minor wording and digit consistency polish needed across `/animals`, `/settings`, and `/recovery`.

### Confirmed Defects Discovered & Root Causes
1. **`/animals` page description word order (`hi`, `mr`)**
   - **Component:** `frontend/src/app/animals/page.tsx:262`
   - **Root cause:** JSX concatenated `` `${t.animals.pageDescription} ${selectedFarmMembership.farm_name}.` ``, forcing English word order onto Hindi and Marathi.
   - **Before → After:**
     - `en`: `Registered cattle and buffalo for Nandini Farm.` → `Registered cattle and buffalo for Nandini Farm.` *(unchanged via `{farm}` placeholder)*
     - `hi`: `पंजीकृत गाय और भैंस के लिए Nandini Farm.` → `Nandini Farm के लिए पंजीकृत गाय और भैंस।`
     - `mr`: `नोंदणीकृत गाई आणि म्हैस यासाठी Nandini Farm.` → `Nandini Farm साठी नोंदणीकृत गाई आणि म्हशी।` (also corrected plural `म्हशी` in `pageDescriptionFallback`)
2. **`/settings` Hindi label consistency (`सेटिंग` vs `सेटिंग्स`)**
   - **File:** `frontend/src/i18n/translations/hi.ts`
   - **Root cause:** `routeMeta.settings` and dashboard/state-view instructions already used plural **`सेटिंग्स`**, while `nav.settings`, `auth.settings`, `settings.saveFarmSettingsButton`, and `settings.failedToLoadSettings` used singular **`सेटिंग`**. (Marathi consistently uses `सेटिंग्ज` everywhere.)
   - **Before → After (`hi.ts`):**
     - `nav.settings`: `सेटिंग` → `सेटिंग्स`
     - `auth.settings`: `फार्म और खाता सेटिंग` → `फार्म और खाता सेटिंग्स`
     - `settings.saveFarmSettingsButton`: `फार्म सेटिंग सहेजें` → `फार्म सेटिंग्स सहेजें`
     - `settings.failedToLoadSettings`: `फार्म सेटिंग लोड करने में विफल।` → `फार्म सेटिंग्स लोड करने में विफल।`
3. **`/recovery` Hindi label consistency (`स्वास्थ्य लाभ` vs `रिकवरी`)**
   - **File:** `frontend/src/i18n/translations/hi.ts`
   - **Root cause:** Sidebar (`nav.recovery`), breadcrumb (`routeMeta.recoveryCrumb`), route title (`routeMeta.recoveryTitle`), and `recovery.title` all used **`स्वास्थ्य लाभ`**, while the page heading and primary tabs/headings (`recovery.pageTitle`, `recovery.farmRecoveryCases`, `recovery.recoveryCases`, `recovery.noCasesRecorded`) used **`रिकवरी`**. (Marathi already uses `आरोग्य लाभ` consistently across all of these.)
   - **Before → After (`hi.ts`):**
     - `recovery.pageTitle`: `रिकवरी` → `स्वास्थ्य लाभ`
     - `recovery.farmRecoveryCases`: `फार्म रिकवरी मामले` → `फार्म स्वास्थ्य लाभ मामले`
     - `recovery.recoveryCases`: `रिकवरी मामले` → `स्वास्थ्य लाभ मामले`
     - `recovery.noCasesRecorded`: `कोई रिकवरी मामले रिकॉर्ड नहीं किए गए।` → `कोई स्वास्थ्य लाभ मामला रिकॉर्ड नहीं किया गया।`

### Digit Consistency Decision
- Marathi (`mr-IN`) displays Devanagari digits for locale-formatted dates via `Intl.DateTimeFormat("mr-IN")` (e.g., `२ डिसें`), while animal counts, tags, IDs, and numeric badges display Western Arabic digits (`1`, `0`, `1234`).
- This is standard browser `Intl` behavior for `mr-IN` vs technical/identifier numerals. No forced Devanagari conversion was applied to IDs, tags, or numeric counts so readability and technical accuracy remain intact.

### Files Modified
- `frontend/src/app/animals/page.tsx` (+4/−1 lines)
- `frontend/src/i18n/translations/en.ts` (+1/−1 line)
- `frontend/src/i18n/translations/hi.ts` (+9/−9 lines)
- `frontend/src/i18n/translations/mr.ts` (+2/−2 lines)

### Browser QA Status (Honest Reporting)
- **Not executed in this turn** due to the browser subagent individual quota limit (`RESOURCE_EXHAUSTED`, HTTP `429`) encountered during DEF-09 and the stopped dev server.
- No unperformed browser checks are claimed as passed. All 3 routes (`/animals`, `/settings`, `/recovery`) are ready for manual visual verification in `en`, `hi`, and `mr` once `npm run dev` is restarted.

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly)
- `git diff --check`: **Pass** (verified in final Git check below)


---

## DEF-11 — Marathi Dialog Close Button Accessible Label

**Date:** 2026-12-29
**Branch:** `feature/multilingual-support`
**Status:** **Implemented & Build-Validated (Live Browser QA Not Executed)** *(final original defect from the 11-item QA register)*

### Original Defect
In the authenticated browser QA pass, the icon-only close button on dialogs (`/animals`, `/animals/[id]`) retained the hardcoded English accessible label **`"Close dialog"`** when the application language was Marathi.

### Root Cause
In the shared Radix dialog primitive `frontend/src/components/ui/dialog.tsx:44`, `<DialogPrimitive.Close>` hardcoded `aria-label="Close dialog"` instead of reading a localized string from `useTranslations()`. A full search of `frontend/src/components/ui/` confirmed this is the **sole** UI primitive with that hardcoded accessible label; all dialogs across the app share `DialogContent`.

### Files Modified
- `frontend/src/i18n/types.ts` (added `closeDialog: string;` under `common`)
- `frontend/src/i18n/translations/en.ts` (added `closeDialog: "Close dialog",`)
- `frontend/src/i18n/translations/hi.ts` (added `closeDialog: "डायलॉग बंद करें",`)
- `frontend/src/i18n/translations/mr.ts` (added `closeDialog: "संवाद बंद करा",`)
- `frontend/src/components/ui/dialog.tsx` (imported `useTranslations` from `@/i18n`, read `const t = useTranslations();` inside `DialogContent`, and replaced `aria-label="Close dialog"` with `aria-label={t.common.closeDialog}`)

### Translation Values
| Key | English (`en`) | Hindi (`hi`) | Marathi (`mr`) |
| --- | --- | --- | --- |
| `common.closeDialog` | `Close dialog` | `डायलॉग बंद करें` | `संवाद बंद करा` |

Visual appearance, close icon (`<X />`), button size/position, Escape-key handling, focus management, and keyboard behavior are completely unchanged.

### Browser QA Status (Honest Reporting)
- **Not executed in this turn** due to the browser subagent individual quota limit (`RESOURCE_EXHAUSTED`, HTTP `429`) encountered during DEF-09 and the stopped dev server.
- No unperformed browser checks (live `en`/`hi`/`mr` dialog close-button inspection, live switching, reload persistence, keyboard Tab/Enter/Escape, responsive 1536px/390px) are claimed as passed.

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly)
- `git diff --check`: **Pass** (verified in final Git check below)
