# VeriHerd — Dynamic Localization Audit & Fix Report

**Date:** 2026-12-28  
**Branch:** `feature/multilingual-support`  
**Base HEAD:** `31fe6b2 mi`  
**Mode:** Implemented, validated, **not committed or pushed**.

---

## 1. Initial Git Branch and Working-Tree Status
- **Branch:** `feature/multilingual-support`
- **HEAD:** `31fe6b2 mi`
- **Initial working-tree status:** Clean (no modified or untracked files)

---

## 2. Root Cause of Untranslated Values
While static UI copy across all 13 functional routes was already migrated to `@/i18n`, several active components rendered **raw backend enum/category strings directly in JSX**:
- **Animals page (`/animals`) & Animal Detail (`/animals/[id]`):** rendered `animal.species`, `animal.breed`, `animal.sex`, `animal.status`, `ev.event_type`, and `VerificationPill` status strings without translation helpers.
- **Topbar farm switcher (`topbar.tsx`):** rendered `{m.farm_name} ({m.membership_role})`, causing raw `"owner"` / `"farmer"` to appear on Settings and every other page in the topbar.
- **Other active pages (`dashboard`, `calfcare`, `reproductive-care`, `recovery`, `welfare`, `traceability`, `smart-shed`):** rendered raw `housing_type`, `registration_status`, `verification_status`, `membership_role`, `event_type`, `vet_verification_status`, `severity`, `reminder_type`, `declaration_type`, `check_type`, `outcome_status`, `tier`, batch/bonus/passport/consent/job `status`.

---

## 3. Files Inspected
- `frontend/src/components/layout/topbar.tsx`
- `frontend/src/app/animals/page.tsx`
- `frontend/src/app/animals/[id]/page.tsx`
- `frontend/src/app/dashboard/page.tsx`
- `frontend/src/app/calfcare/page.tsx`
- `frontend/src/app/reproductive-care/page.tsx`
- `frontend/src/app/recovery/page.tsx`
- `frontend/src/app/welfare/page.tsx`
- `frontend/src/app/traceability/page.tsx`
- `frontend/src/app/smart-shed/page.tsx`
- `frontend/src/app/settings/page.tsx` (already using localized `formatRole`, `formatHousingType`, `formatMembershipStatus`)
- `frontend/src/components/shared/farm-identity-placeholder.tsx` (already using localized `formatRoleLabel`)
- `frontend/src/data/mock-data.ts` & `frontend/src/components/animals/add-animal-dialog.tsx` (to verify supported dairy breeds)
- `frontend/src/i18n/{index.ts,types.ts,translations/{en,hi,mr}.ts}`

---

## 4. Files Modified / Created

**Created (2):**
1. `frontend/src/i18n/dynamic-labels.ts` — centralized presentation-layer formatters.
2. `docs/dynamic-localization-fix-report.md` — this report.

**Modified (15):**
1. `frontend/src/i18n/index.ts` — re-exports the 6 dynamic label formatters.
2. `frontend/src/i18n/types.ts` — added `breeds` (11 keys) and `dynamicLabels` (44 keys).
3. `frontend/src/i18n/translations/en.ts` — added English values (55 new keys).
4. `frontend/src/i18n/translations/hi.ts` — added Hindi values (55 new keys).
5. `frontend/src/i18n/translations/mr.ts` — added Marathi values (55 new keys).
6. `frontend/src/components/layout/topbar.tsx`
7. `frontend/src/app/animals/page.tsx`
8. `frontend/src/app/animals/[id]/page.tsx`
9. `frontend/src/app/dashboard/page.tsx`
10. `frontend/src/app/calfcare/page.tsx`
11. `frontend/src/app/reproductive-care/page.tsx`
12. `frontend/src/app/recovery/page.tsx`
13. `frontend/src/app/welfare/page.tsx`
14. `frontend/src/app/traceability/page.tsx`
15. `frontend/src/app/smart-shed/page.tsx`

---

## 5. New Translation Keys & Values (`en` / `hi` / `mr`)

### `breeds` (11 keys)

| Key | English (`en`) | Hindi (`hi`) | Marathi (`mr`) |
|---|---|---|---|
| `gir` | Gir | गिर | गिर |
| `sahiwal` | Sahiwal | साहीवाल | साहीवाल |
| `redSindhi` | Red Sindhi | लाल सिंधी | लाल सिंधी |
| `murrah` | Murrah | मुर्रा | मुऱ्हा |
| `murrahBuffalo` | Murrah buffalo | मुर्रा भैंस | मुऱ्हा म्हैस |
| `mehsana` | Mehsana | मेहसाणा | मेहसाणा |
| `mehsanaBuffalo` | Mehsana buffalo | मेहसाणा भैंस | मेहसाणा म्हैस |
| `jersey` | Jersey | जर्सी | जर्सी |
| `jerseyCrossbred` | Jersey crossbred | जर्सी संकर | जर्सी संकरित |
| `holsteinFriesian` | Holstein Friesian | होल्स्टीन फ्रीज़ियन | होल्स्टीन फ्रिझियन |
| `holsteinFriesianCrossbred` | Holstein Friesian crossbred | होल्स्टीन फ्रीज़ियन संकर | होल्स्टीन फ्रिझियन संकरित |

### `dynamicLabels` (44 keys)

| Key | English (`en`) | Hindi (`hi`) | Marathi (`mr`) |
|---|---|---|---|
| `coopAdmin` | Cooperative Admin | सहकारी एडमिन | सहकारी प्रशासक |
| `coopAnalyst` | Cooperative Analyst | सहकारी विश्लेषक | सहकारी विश्लेषक |
| `coopViewer` | Cooperative Viewer | सहकारी दर्शक | सहकारी प्रेक्षक |
| `ngoAdmin` | NGO Admin | NGO एडमिन | NGO प्रशासक |
| `ngoStaff` | NGO Staff | NGO कर्मचारी | NGO कर्मचारी |
| `transferred` | Transferred | स्थानांतरित | हस्तांतरित |
| `sold` | Sold | बेचा गया | विक्री झाले |
| `inactive` | Inactive | निष्क्रिय | निष्क्रिय |
| `verified` | Verified | सत्यापित | सत्यापित |
| `flagged` | Flagged | चिह्नित | चिन्हांकित |
| `accepted` | Accepted | स्वीकृत | स्वीकारले |
| `rejected` | Rejected | अस्वीकृत | नाकारले |
| `processing` | Processing | प्रसंस्करण में | प्रक्रिया सुरू |
| `draft` | Draft | ड्राफ्ट | मसुदा |
| `published` | Published | प्रकाशित | प्रकाशित |
| `pendingApproval` | Pending Approval | अनुमोदन लंबित | मंजुरी प्रलंबित |
| `calculated` | Calculated | गणना की गई | गणना केली |
| `paid` | Paid | भुगतान किया गया | देय पूर्ण |
| `expired` | Expired | समाप्त | मुदत संपली |
| `superseded` | Superseded | प्रतिस्थापित | बदललेले |
| `registered` | Registered | पंजीकृत | नोंदणीकृत |
| `listedForAdoption` | Listed for Adoption | गोद लेने हेतु सूचीबद्ध | दत्तक घेण्यासाठी सूचीबद्ध |
| `claimed` | Claimed | दावा किया गया | दावा केला |
| `handedOver` | Handed Over | सौंप दिया गया | सुपूर्द केले |
| `escalated` | Escalated | आगे बढ़ाया गया | पुढे पाठवले |
| `needsFollowup` | Needs Follow-up | फ़ॉलो-अप आवश्यक | पाठपुरावा आवश्यक |
| `insufficientEvidence` | Insufficient Evidence | अपर्याप्त साक्ष्य | अपुरा पुरावा |
| `pendingVetVerification` | Pending Vet Verification | पशु चिकित्सक सत्यापन लंबित | पशुवैद्य पडताळणी प्रलंबित |
| `confirmedAlive` | Confirmed Alive | जीवित पुष्टि | जिवंत असल्याची खात्री |
| `concernFlagged` | Concern Flagged | चिंता चिह्नित | चिंता चिन्हांकित |
| `serviceAi` | Service / AI | कृत्रिम गर्भाधान | कृत्रिम रेतन |
| `pregnancyCheck` | Pregnancy Check | गर्भ जांच | गर्भ तपासणी |
| `calving` | Calving | प्रसव | व्यायणे |
| `complication` | Complication | जटिलता | गुंतागुंत |
| `routineAudit` | Routine Audit | नियमित ऑडिट | नियमित तपासणी |
| `flaggedCaseReview` | Flagged Case Review | चिह्नित मामले की समीक्षा | चिन्हांकित प्रकरण पुनरावलोकन |
| `drugSpotCheck` | Drug Spot Check | दवा जांच | औषध तपासणी |
| `calfAdoptionCheck` | Calf Adoption Check | बछड़ा गोद लेने की जांच | वासरू दत्तक तपासणी |
| `upcomingDue` | Upcoming Due | आगामी देय | आगामी देय |
| `dueToday` | Due Today | आज देय | आज देय |
| `overdueFollowup` | Overdue Follow-up | अतिदेय फ़ॉलो-अप | थकीत पाठपुरावा |
| `mild` | Mild | हल्का | सौम्य |
| `moderate` | Moderate | मध्यम | मध्यम |
| `severe` | Severe | गंभीर | गंभीर |

*Reused existing keys where already defined:* `t.reports.species{Cow,Buffalo}`, `t.reports.sex{Female,Male,Unknown}`, `t.settings.role*`, `t.settings.housing*`, `t.settings.status*`, `t.animals.status*`, `t.recovery.status*`, `t.recovery.{interventionDrugRecord,zeroOxytocinPledge,withdrawalNotice,other}`, `t.reports.caseStatus*`, `t.badges.{approved,adopted}`, and `t.traceability.batchDetails.tier*`.

---

## 6. Dynamic Enum Mappings Implemented (`frontend/src/i18n/dynamic-labels.ts`)
- `formatSpeciesLabel(species, t)` — `cow`, `buffalo`; fallback returns raw `species`.
- `formatSexLabel(sex, t)` — `female`, `male`, `unknown`; fallback returns raw `sex`.
- `formatBreedLabel(breed, t)` — 11 supported dairy breeds; custom/unlisted breeds returned verbatim.
- `formatRoleLabel(role, t)` — `owner`, `farmer`, `veterinarian`, `inspector`, `viewer`, `standard`, `platform_admin`, `coop_admin`, `coop_analyst`, `coop_viewer`, `ngo_admin`, `ngo_staff`; fallback returns raw `role`.
- `formatHousingTypeLabel(housing, t)` — `loose`, `tied`, `mixed`, `unknown`; fallback returns raw `housing`.
- `formatDynamicStatusLabel(value, t)` — lifecycle, verification, workflow, event, check, reminder, declaration, tier, and severity enums; fallback returns `value.replace(/_/g, " ")`.

All mappings operate strictly at the frontend display layer without mutating API payloads, database values, or authorization checks.

---

## 7. Components & Routes Covered
- `topbar.tsx` (all authenticated routes): farm selector role label (`owner` → `मालक` / `स्वामी`).
- `/animals` (desktop table & mobile cards): species, breed, sex, non-active/non-deceased statuses.
- `/animals/[id]`: species, breed, sex, status badge, reproductive event types, `VerificationPill`.
- `/dashboard`: farm housing type summary.
- `/calfcare`: calf registration status, NGO verification status, NGO membership roles.
- `/reproductive-care`: animal species in selector, event type, vet verification status, complication severity.
- `/recovery`: reminder type, drug declaration type, drug verification status.
- `/welfare`: field check type, outcome status, welfare tier.
- `/traceability`: milk batch status, bonus run status, passport status, consent status.
- `/smart-shed`: job status badge.

---

## 8. Values Intentionally Left Untranslated
- Proper names & user-entered data: farm names (e.g., `Nandini Farm`), animal names (e.g., `Surbhi`), user names, email addresses, custom unlisted breeds, free-text notes.
- Identifiers & technical values: UUIDs, Pashu Aadhaar tags, batch codes, QR codes, CSV filenames/headers, backend `ApiError.detail`, `data.privacy_note`, and machine-readable behavior tokens (`STANDING`, `LYING`, `WALKING`, `INACTIVE`, `UNKNOWN`, `FEEDING`, `DRINKING`, `FPS`).

---

## 9. Validation Results
- **AST dictionary parity:** Passed (`en`: **1,245**, `hi`: **1,245**, `mr`: **1,245** leaf keys; 0 duplicates, 0 missing, 0 extra).
- **TypeScript (`npx tsc --noEmit`):** Passed (`TSC_EXIT:0`).
- **ESLint (`npm run lint`):** Passed (`LINT_EXIT:0`, `✔ No ESLint warnings or errors`).
- **Production build (`npm run build`):** Passed (`BUILD_EXIT:0`, all 16 routes generated cleanly). *(Note: an initial build run collided with the long-running background dev server hitting OOM; after the dev server exited, the clean re-run succeeded with exit `0`.)*
- **Git diff check (`git diff --check`):** Passed (exit `0`; Windows LF→CRLF notices only).
- **Automated unit/E2E tests:** Not configured in `frontend/package.json`.
- **Browser tests:** Not executed automatically in this turn (see checklist below).

---

## 10. Remaining Limitations
- Live browser verification of the updated dynamic labels in English, Hindi, and Marathi should be run manually.
- Unlisted custom breeds entered by users are intentionally preserved verbatim rather than auto-translated.
- Five unimported prototype components remain untouched pending team confirmation.

---

## 11. Manual Browser QA Checklist
- [ ] **Topbar (`/settings`, `/dashboard`, etc.):** Switch to Marathi/Hindi and confirm farm dropdown shows `(मालक)` / `(स्वामी)` instead of `(owner)`.
- [ ] **Animals (`/animals`):** Confirm desktop table & mobile cards show `गाय` / `गिर` / `मादी` (Marathi) and `गाय` / `गिर` / `मादा` (Hindi), while animal names (`Surbhi`) and farm names (`Nandini Farm`) stay unchanged.
- [ ] **Animal Detail (`/animals/[id]`):** Verify species, breed, sex, status badge, event types, and `VerificationPill` labels update immediately on language switch.
- [ ] **Dashboard (`/dashboard`):** Confirm farm housing type is localized.
- [ ] **Calfcare (`/calfcare`), Reproductive Care (`/reproductive-care`), Recovery (`/recovery`), Welfare (`/welfare`), Traceability (`/traceability`), Smart Shed (`/smart-shed`):** Confirm status/type/severity/tier/role badges update in `en`, `hi`, and `mr`.
- [ ] **Persistence:** Refresh the page after switching to Hindi/Marathi and confirm the selected language and dynamic labels persist.
