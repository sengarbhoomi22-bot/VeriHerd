# VeriHerd — Sign-In Page Language Selector Report

**Date:** 2026-12-28  
**Branch:** `feature/multilingual-support`  
**Base HEAD:** `78945d7 we`  
**Mode:** Implemented, validated, **not committed or pushed**.

---

## 1. Problem Addressed
Users could not choose English (`en`), Hindi (`hi`), or Marathi (`mr`) before signing in because `/login` did not render the existing `LanguageSelector` component.

---

## 2. Files Inspected
- `frontend/src/app/login/page.tsx`
- `frontend/src/components/layout/language-selector.tsx`
- `frontend/src/contexts/language-context.tsx` (unchanged — already in root layout with `localStorage` persistence)

---

## 3. Files Created / Modified

**Modified (2):**
1. `frontend/src/components/layout/language-selector.tsx`
   - Added an optional `variant?: "topbar" | "surface"` prop (defaults to `"topbar"`, preserving the authenticated topbar appearance and behavior identically).
   - The `"surface"` variant uses light-surface styling (`border-border bg-white text-charcoal hover:bg-warm/60 focus:ring-forest focus:border-forest`) to match the `/login` warm-canvas aesthetic.
   - Reuses the exact same `useLanguage()`, `LANGUAGES`, `localStorage` persistence, SSR hydration guard (`isHydrated`), and translated `aria-label={t.header.selectLanguage}`.
2. `frontend/src/app/login/page.tsx`
   - Imported and rendered `<LanguageSelector variant="surface" />` in the upper-right corner (in-flow right-aligned above the card on mobile so it never overlaps; `fixed right-6 top-6` on `sm+` desktop viewports).
   - Updated the sign-in heading from hardcoded `BRAND.fullName` to `t.brand.fullName` (and removed unused `BRAND` import) so the heading updates consistently when switching languages.
   - Added `aria-hidden="true"` to the decorative `ShieldCheck` icon.

**Created (1):**
1. `docs/login-language-selector-report.md` — this report.

---

## 4. Component Reuse & Refactoring Details
- No new language context, hook, state, or `localStorage` key was introduced.
- `LanguageSelector` remains a single shared component used by both `Topbar` (default `variant="topbar"`) and `/login` (`variant="surface"`).
- Keyboard navigation, Radix `Select` semantics, visible focus ring, and `aria-label={t.header.selectLanguage}` are all preserved.

---

## 5. Language Persistence & Localization Behavior
- Uses the existing `LanguageProvider` (`${BRAND.storagePrefix}:language` in `localStorage`).
- Selecting English (`en`), Hindi (`hi`), or Marathi (`mr`) updates `t.*` immediately on `/login` (heading, subtitle, tabs, labels, placeholders, buttons, password-reset text, and toasts), updates `document.documentElement.lang`, persists across refreshes, and carries over after signing in.
- SSR/hydration safety is preserved via `isHydrated` in `LanguageSelector`.
- Authentication logic, Supabase integration, session handling, and redirects are untouched.

---

## 6. UI Placement & Responsive Behavior
- **Mobile (`< sm`):** Rendered in normal document flow right-aligned above the sign-in card (`w-full max-w-md mx-auto flex justify-end mb-4`), avoiding any overlap with the logo or form.
- **Desktop (`sm+`):** Positioned cleanly in the upper-right corner (`sm:fixed sm:right-6 sm:top-6 sm:w-auto sm:mb-0 z-10`).

---

## 7. Validation Results
- **TypeScript (`npx tsc --noEmit`):** Pass (`TSC_EXIT:0`).
- **ESLint (`npm run lint`):** Pass (`LINT_EXIT:0`, `✔ No ESLint warnings or errors`).
- **Production build (`npm run build`):** Pass (`BUILD_EXIT:0`, all 16 routes generated cleanly; `/login  9.27 kB  231 kB`).
- **Diff check (`git diff --check`):** Pass (exit `0`; Windows LF→CRLF notice on `language-selector.tsx` only).
- **Remaining `BRAND` references in `login/page.tsx`:** None (all 5 dynamic UI occurrences use `t.brand.name` / `t.brand.fullName`).

---

## 8. Browser QA Status
- **Automated browser QA:** **Not performed** in this session (Chrome remote debugging was unavailable).
- **Manual verification checklist (untested in browser):**
  - [ ] Open `/login` while signed out and confirm the selector appears in the upper-right area on desktop and cleanly above the card on mobile.
  - [ ] Switch between **English**, **हिन्दी**, and **मराठी** and confirm headings, labels, placeholders, buttons, and errors update immediately.
  - [ ] Refresh `/login` after selecting Hindi/Marathi and confirm persistence.
  - [ ] Sign in and verify the chosen language carries into `/dashboard`.

---

## 9. Known Limitations
- Live interactive browser verification across desktop/mobile viewports remains to be performed manually.
- Authenticated topbar selector appearance is unchanged (default `variant="topbar"`).
