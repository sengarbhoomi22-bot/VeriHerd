# VeriHerd — AI Voice Assistant Implementation Progress

## Step 1 of 5 — Shared Floating Assistant UI Foundation

**Date:** 2026-12-30
**Branch:** `feature/multilingual-support`
**Initial HEAD:** `4ffb561 km` (clean working tree)
**Status:** Implemented & Statically Validated *(Live browser QA not executed in this turn — see Known Limitations)*

### Scope Completed
- Added a floating bottom-right AI assistant launcher and expandable panel mounted inside the authenticated return branch of `frontend/src/components/layout/app-shell.tsx`.
- Excluded automatically from `/login`, unauthenticated public `/traceability/[batchId]` routes, and during auth hydration.
- Offset Sonner `<Toaster>` in `frontend/src/app/layout.tsx` (`offset={{ bottom: 80, right: 20 }}`, `mobileOffset={{ bottom: 80, right: 12, left: 12 }}`) so bottom-right notifications clear the floating launcher.
- Added complete typed `assistant` translation namespace in English (`en`), Hindi (`hi`), and Marathi (`mr`).
- Used existing VeriHerd design tokens (`#FFFDF8` canvas/surface, `#315E43` deep green header, `#2B1B16` 2px ink borders, accent gold) and `no-print`.
- Implemented keyboard accessibility: `aria-expanded`, `aria-controls`, `aria-labelledby`, accessible close button, `Escape` key closes panel and restores focus to launcher button.
- Microphone and Send buttons are **visibly disabled** in Step 1 with clear accessible explanations and tooltips.
- Zero fake AI responses, zero backend calls, zero Gemini SDK/API integration, zero audio recording, zero transcription, and zero text-to-speech.

### Files Created
- `frontend/src/components/assistant/ai-assistant-widget.tsx`
- `frontend/src/components/assistant/assistant-panel.tsx`
- `frontend/src/components/assistant/assistant-header.tsx`
- `frontend/src/components/assistant/assistant-welcome.tsx`
- `frontend/src/components/assistant/assistant-suggestions.tsx`
- `frontend/src/components/assistant/assistant-message-list.tsx`
- `frontend/src/components/assistant/assistant-composer.tsx`
- `docs/ai-voice-assistant-progress.md`

### Files Modified
- `frontend/src/components/layout/app-shell.tsx` (mounted `<AiAssistantWidget />` in authenticated shell branch)
- `frontend/src/app/layout.tsx` (added bottom-right Toaster offset to clear floating launcher)
- `frontend/src/i18n/types.ts` (added `assistant` namespace types)
- `frontend/src/i18n/translations/en.ts` (added English `assistant` translations)
- `frontend/src/i18n/translations/hi.ts` (added Hindi `assistant` translations)
- `frontend/src/i18n/translations/mr.ts` (added Marathi `assistant` translations)

### Translation Coverage
- Complete parity across `en`, `hi`, and `mr` for all 27 keys in `assistant`: title, launcher open/close labels, close label, active farm label, welcome title/description, 4 capability bullets, preview-mode not-connected notice, suggestions heading + 4 static question chips, empty state label, textarea placeholder/label, send label + disabled reason, microphone label + disabled reason, and educational veterinary disclaimer.
- Verified zero unused keys or type mismatches via `npx tsc --noEmit`.

### Automated Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, `✔ No ESLint warnings or errors`)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly)
- `git diff --check`: **Pass** (verified in final Git check)

### Browser QA Results & Known Limitations
- **Not executed in this turn** because the browser subagent previously hit `RESOURCE_EXHAUSTED (code 429)` and no dev server is currently running. No unperformed browser checks are claimed as passed.
- Recommended manual smoke check after `npm run dev`:
  1. Confirm launcher does not appear on `/login` or unauthenticated `/traceability/[batchId]`.
  2. Sign in and confirm launcher opens/closes the panel and closes on `Escape` with focus returned.
  3. Switch `en` → `hi` → `mr` and verify all text updates immediately.
  4. Confirm desktop (`1536px`) and mobile (`390px`) layouts have no horizontal overflow and toasts clear the launcher.
  5. Confirm both Microphone and Send buttons are disabled and no fake response is shown.

### Scope Confirmation
- No backend code, API routes, database migrations, packages, Gemini SDK, or audio/speech features were added.

### Suggested Commit Message
`feat(assistant): add floating assistant UI shell and i18n`


---

## Step 1 Refinement — Rename Assistant to Localized "Vatasara Assistant"

**Date:** 2026-12-30
**Branch:** `feature/multilingual-support`

### Exact Translations Implemented
| Key (`assistant.*`) | English (`en`) | Hindi (`hi`) | Marathi (`mr`) |
| --- | --- | --- | --- |
| `title` | `Vatasara Assistant` | `वातसारा सहायक` | `वातसारा सहाय्यक` |
| `launcherOpen` | `Open Vatasara Assistant` | `वातसारा सहायक खोलें` | `वातसारा सहाय्यक उघडा` |
| `launcherClose` | `Close Vatasara Assistant` | `वातसारा सहायक बंद करें` | `वातसारा सहाय्यक बंद करा` |
| `panelLabel` | `Vatasara Assistant panel` | `वातसारा सहायक पैनल` | `वातसारा सहाय्यक पॅनेल` |
| `welcomeTitle` | `Welcome to Vatasara Assistant` | `वातसारा सहायक में आपका स्वागत है` | `वातसारा सहाय्यकमध्ये आपले स्वागत आहे` |
| `inputLabel` | `Ask Vatasara Assistant` | `वातसारा सहायक से पूछें` | `वातसारा सहाय्यकाला विचारा` |

### Additional Refinement
- Added localized `title={open ? t.assistant.launcherClose : t.assistant.launcherOpen}` tooltip to the floating launcher button in `frontend/src/components/assistant/ai-assistant-widget.tsx`.
- Product-level references (`capWorkflows` and `suggestionUseVeriHerd`) and internal TypeScript/component identifiers were left untouched.
- Confirmed zero remaining `"VeriHerd Assistant"`, `"VeriHerd सहायक"`, or `"VeriHerd सहाय्यक"` strings across `frontend/src/components/assistant/` and `frontend/src/i18n/translations/`.

### Validation Results
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly)
- `git diff --check`: **Pass** (verified in final Git check)
- Live browser QA: **Not executed in this turn** (browser subagent quota limit `429` and stopped dev server).


---

## Step 1 Additional Branding Correction — Welcome Bullet & Suggested Question

**Date:** 2026-12-30
**Branch:** `feature/multilingual-support`

### References Found & Corrected
| Key (`assistant.*`) | Language | Before | After |
| --- | --- | --- | --- |
| `capWorkflows` | `en` | `VeriHerd features and workflows` | `Vatasara features and functionality` |
| `capWorkflows` | `hi` | `VeriHerd सुविधाएं और वर्कफ़्लो` | `वातसारा की विशेषताएँ और कार्यप्रणाली` |
| `capWorkflows` | `mr` | `VeriHerd वैशिष्ट्ये आणि कार्यपद्धती` | `वातसाराची वैशिष्ट्ये आणि कार्यपद्धती` |
| `suggestionUseVeriHerd` | `en` | `How do I use VeriHerd?` | `How do I use Vatasara?` |
| `suggestionUseVeriHerd` | `hi` | `मैं VeriHerd का उपयोग कैसे करूं?` | `मैं वातसारा का उपयोग कैसे करूँ?` |
| `suggestionUseVeriHerd` | `mr` | `मी VeriHerd कसे वापरू?` | `मी वातसारा कसे वापरू?` |

### Verification
- Search confirmed **zero user-facing `"VeriHerd"` references** remain in `frontend/src/components/assistant/` or in any assistant translation value across `en.ts`, `hi.ts`, and `mr.ts` (only the internal TypeScript key identifier `suggestionUseVeriHerd` and file-header comments remain, as required).
- `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
- `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
- `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly)
- `git diff --check`: **Pass** (verified below)
- Live browser QA: **Not executed in this turn** (browser subagent quota limit `429` and dev server stopped).


---

## Step 2 of 5 — Secure Gemini Backend & Typed Multilingual Text Chat

**Date:** 2026-12-30
**Branch:** `feature/multilingual-support`
**Initial HEAD:** `b574856 kv` (clean working tree)
**Status:** Implemented & Validated *(mock-provider backend tests + frontend static/build validation passed; live Gemini API test and live browser QA not executed in this turn)*

### Scope Completed
- Added backend-only Gemini SDK dependency `google-genai>=1.0.0,<2.0.0` to `backend/requirements.txt` (imported lazily inside `GeminiAssistantProvider`).
- Added environment-based settings to `backend/app/core/config.py` and safe empty placeholders to `backend/.env.example`:
  - `GEMINI_API_KEY`, `GEMINI_ASSISTANT_ENABLED`, `GEMINI_ASSISTANT_MODEL` (`gemini-2.5-flash`), `GEMINI_ASSISTANT_TIMEOUT_SECONDS` (`20.0`), `GEMINI_ASSISTANT_MAX_HISTORY_TURNS` (`10`), `GEMINI_ASSISTANT_MAX_MESSAGE_LENGTH` (`2000`), `GEMINI_ASSISTANT_RATE_LIMIT_REQUESTS` (`20`), `GEMINI_ASSISTANT_RATE_LIMIT_WINDOW_SECONDS` (`60`).
- Created modular assistant service package under `backend/app/services/assistant/`:
  - `base.py` — `AssistantProvider` protocol, `AssistantTurn`, normalized error hierarchy (`503`/`504`/`429`/`502`).
  - `gemini_provider.py` — `GeminiAssistantProvider` isolating all `google-genai` SDK calls and classifying raw errors without leaking keys, prompts, or stack traces.
  - `rate_limit.py` — `BoundedUserRateLimiter` (thread-safe LRU-bounded process-local sliding-window limiter; documented as single-worker only).
  - `assistant_service.py` — server-controlled multilingual system prompt (`Vatasara Assistant` / `वातसारा सहायक` / `वातसारा सहाय्यक`), veterinary safety rules, general-chat-only scope (zero farm/animal/clinical DB queries), and prompt-injection defense.
- Added Pydantic schemas (`backend/app/schemas/assistant.py`) with `extra="forbid"`, non-empty trimming, strict role/language literals, and bounded lengths.
- Created authenticated router `backend/app/api/v1/endpoints/assistant.py` and registered it in `backend/app/api/v1/router.py`:
  - `GET /api/v1/assistant/status` (`get_current_user`)
  - `POST /api/v1/assistant/chat` (`get_current_user`, `get_request_id`, injectable provider & rate limiter)
- Preserved existing deterministic `backend/app/api/v1/endpoints/ai.py` and `backend/app/services/ai.py` completely untouched.
- Wired the Step 1 floating UI (`assistant-panel.tsx`, `assistant-message-list.tsx`, `assistant-composer.tsx`) to `vatasaraApi.assistant.chat` via `frontend/src/types/api.ts` and `frontend/src/services/vatasara-api.ts` with Enter-to-send, Shift+Enter newline, duplicate-send prevention, `AbortController` cleanup, in-memory bounded history (20 messages), Retry on failure, localized error messages (`en`, `hi`, `mr`), and Microphone button kept disabled.

### Security & Privacy Controls
- Zero `NEXT_PUBLIC_GEMINI_API_KEY` or browser-side key usage; `backend/.env` confirmed ignored by `.gitignore:21`.
- Disabled assistant or missing key fails closed with HTTP `503` (never returns fake AI responses).
- User identity derived strictly from `get_current_user()`.
- Extra fields (`user_id`, `system_instruction`, etc.) and `system` history roles rejected with `422`.
- Zero farm/animal/clinical database queries in Step 2; zero PostgreSQL conversation storage or migrations.
- Process-local per-user sliding-window rate limiter (`max_users=4096`) returns `429` when exceeded (not distributed across multiple workers).

### Test Coverage & Validation Results
- **Backend pytest (mock provider — zero live Gemini calls):**
  - `pytest tests/test_assistant_api.py tests/test_ai_summaries_api.py tests/test_config.py -v`: **Pass** (`17 passed, 1 warning in 5.96s`)
  - Covers: `401` unauthenticated, `en`/`hi`/`mr` localized identities & instructions, `422` empty/unsupported language/system role/extra fields, oversized message & history, `503` disabled & missing key, `504` timeout, `429` upstream & per-user rate limit, secret-safe error classification, prompt-injection isolation, plus existing `ai_summaries` and `config` regressions.
- **Live Gemini API test:** Not executed in this turn (no live call performed).
- **Frontend static/build validation:**
  - `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
  - `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
  - `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly)
  - `git diff --check`: **Pass** (verified in final Git check)
- **Live browser QA:** Not executed in this turn (browser subagent quota limit `429`).

### Known Limitations & Out-of-Scope
- `BoundedUserRateLimiter` is process-local (single worker); multi-worker production requires Redis or gateway rate limiting.
- `google-genai` must be installed in the runtime backend environment (`pip install -r backend/requirements.txt`) to enable live Gemini calls.
- Steps 3–5 (farm-specific context, audio recording/transcription, TTS playback) are intentionally NOT started.

### Suggested Commit Message
`feat(assistant): add secure Gemini-powered multilingual chat`


---

## Step 2 Focused Security & Test-Coverage Audit

**Date:** 2026-12-30
**Branch:** `feature/multilingual-support`

### Audit Findings & Additions
- **Security audit:** All 16 backend security checks passed (`get_current_user` on both `/status` and `/chat`, `extra="forbid"` rejecting `user_id`/`system_instruction`, zero DB queries in Step 2, safe `503`/`504`/`429`/`502` mappings, secret-safe logging/errors, lazy `google-genai` import, bounded LRU process-local rate limiter).
- **Test coverage gaps filled** in `backend/tests/test_assistant_api.py`:
  1. `test_unauthenticated_status_rejected_401` — verifies `GET /api/v1/assistant/status` returns `401` unauthenticated.
  2. `test_empty_provider_reply_returns_502_and_limiter_bounds_memory` — verifies blank reply returns `502` and `BoundedUserRateLimiter(max_users=2)` evicts LRU entry `u1`.
  3. `test_chat_endpoint_does_not_depend_on_farm_db_session` — overrides `get_db` to raise `AssertionError` and confirms `POST /api/v1/assistant/chat` succeeds without touching the database.
- **No production application code defects found**; frontend `tsc`, `lint`, and `build` remained unchanged (`TSC_EXIT:0`, `LINT_EXIT:0`, `BUILD_EXIT:0` from Step 2 build).
- **Pytest after audit additions:** **Pass** (`20 passed, 1 warning in 6.64s`).


---

## Step 3 of 5 — Platform Knowledge & Authorized Farm-Aware Intelligence

**Date:** 2026-12-30
**Branch:** `feature/multilingual-support`
**Initial HEAD:** `bfa2e81 ks` (clean working tree)
**Status:** Implemented & Validated *(25/25 backend pytest passed; frontend validation recorded below; live Gemini & browser QA not executed in this turn)*

### Architecture Implemented
- **`backend/app/services/assistant/knowledge_service.py`**:
  - Curated `PLATFORM_KNOWLEDGE_SUMMARY` describing only verified Vatasara modules (`/dashboard`, `/animals`, `/animals/[id]`, `/reproductive-care`, `/recovery`, `/welfare`, `/calfcare`, `/smart-shed`, `/traceability`, `/reports`, `/settings`), roles, languages, and Phase 1/2 boundaries.
  - Deterministic `classify_intent(message)` covering `GENERAL_PLATFORM`, `FARM_OVERVIEW`, `ANIMAL_INFORMATION`, `REPRODUCTION`, `RECOVERY`, `INTERVENTIONS`, `WELFARE`, `CALFCARE`, `PASSPORT`, and `TRACEABILITY`.
  - `is_mutation_request(message)` detecting write/change intents to enforce read-only refusal guidance.
- **`backend/app/services/assistant/farm_context_service.py`**:
  - Strictly validates `farm_id` via existing `require_active_farm_member(db, actor, farm_id)` from `app.services.animals` (zero `platform_admin` bypass; enforces `DEMO_FARM_ID` pinning in demo mode; returns `404` on cross-farm or missing membership).
  - Bounded read-only retrieval reusing existing repositories (`animals`, `reproduction`, `recovery`, `interventions`, `welfare`, `calfcare`).
  - Limits: 10 animals, 10 recovery cases, 5 reminders, 5 events/interventions per animal (first 3 animals), 3 welfare tiers, 10 calves. Sets `truncated=True` when totals exceed bounds.
  - Never includes personal emails, phone numbers, credentials, or raw full DB rows.
  - Respects Option A post-transfer privacy by scoping every animal/event/case/intervention lookup to `farm.id`.
- **`backend/app/services/assistant/context_builder.py`**:
  - Separates server-controlled instructions from delimited reference data blocks (`<<<VERIFIED_PLATFORM_KNOWLEDGE_DATA>>>`, `<<<AUTHORIZED_FARM_REFERENCE_DATA>>>`).
  - Enforces veterinary safety, historical-vs-current distinction, read-only rules, exact bracketed ID citations, and prompt-injection defense.
- **API & Schema Updates (`backend/app/schemas/assistant.py`, `endpoints/assistant.py`, `assistant_service.py`)**:
  - Added optional `farm_id: uuid.UUID | None = None` to `AssistantChatRequest` (backward compatible).
  - Added `context_used: bool = False`, `citations: list[str]`, and `farm_id: uuid.UUID | None = None` to `AssistantChatResponse`.
  - When `farm_id` is omitted, zero database queries are executed.
- **Frontend Integration**:
  - Updated `frontend/src/types/api.ts`, `frontend/src/i18n/{types,translations/{en,hi,mr}}.ts` (`sourcesLabel` + farm-aware `notConnectedNotice`).
  - Updated `assistant-panel.tsx` to pass `selectedFarmId` from `useAuth()` and pass verified `citations` to `assistant-message-list.tsx` for concise display.

### Preserved Boundaries
- Existing deterministic `backend/app/api/v1/endpoints/ai.py` and `backend/app/services/ai.py`: **untouched**.
- Zero write/mutation capabilities or DB migrations added.
- Steps 4–5 (voice recording, transcription, TTS) **not started**.

### Validation Results
- **Backend pytest:** `pytest tests/test_assistant_api.py tests/test_assistant_context.py tests/test_ai_summaries_api.py tests/test_config.py -v` — **Pass** (`25 passed, 1 warning in 4.10s`).
- **Frontend `tsc`/`lint`/`build`:**
  - `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
  - `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
  - `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly)
  - `git diff --check`: **Pass** (verified in final Git check)
- **Live Gemini API / Browser QA:** Not executed in this turn (browser subagent quota limit `429`).

### Suggested Commit Message
`feat(assistant): add authorized farm-aware intelligence`


---

## Step 3 Security & Integration Audit

**Date:** 2026-12-30
**Branch:** `feature/multilingual-support`

### Additional API-Level Tests Added (`backend/tests/test_assistant_context.py`)
1. `test_api_level_invalid_farm_id_and_demo_override_rejected` — tests invalid UUID `farm_id` (`422`), demo user accessing `DEMO_FARM_ID` (`200`), and demo user attempting real farm override (`404`) through `POST /api/v1/assistant/chat`.
2. `test_api_level_option_a_post_transfer_and_no_pii_leak` — transfers an animal from Farm A to Farm B and verifies via `POST /api/v1/assistant/chat` that Farm B receives **zero** Farm A reproductive event IDs and **zero** owner email addresses inside the provider system instruction or citations.
3. `test_api_level_mutation_request_is_read_only` — sends `"Please delete cow Gauri right now"` via `POST /api/v1/assistant/chat` and asserts the read-only refusal instruction is injected and no records are deleted or mutated.

### Audit Findings
- **No production code defects found.** All API-level authorization, cross-farm isolation (`404`), `platform_admin` denial (`404`), demo-mode `DEMO_FARM_ID` pinning (`404`), Option A post-transfer privacy, prompt-injection delimiting, read-only enforcement, and backward compatibility without `farm_id` passed.
- **Note / Limitation:** `test_assistant_context.py` patches the repository list helpers onto `Step5Store` because `Step5Store` does not back a full PostgreSQL SQLAlchemy engine. Real PostgreSQL integration testing and live Gemini API / browser QA remain unexecuted.
- **Backend pytest:** `pytest tests/test_assistant_api.py tests/test_assistant_context.py tests/test_ai_summaries_api.py tests/test_config.py -v` — **Pass** (`28 passed, 1 warning in 4.40s`).
- **Frontend validation:** `npx tsc --noEmit` (`TSC_EXIT:0`), `npm run lint` (`LINT_EXIT:0`, zero warnings/errors), `npm run build` (`BUILD_EXIT:0`, all 16 routes compiled cleanly), `git diff --check` (exit `0`).


---

## Step 4 of 5 — Multilingual Voice Input & Transcription

**Date:** 2026-12-30
**Branch:** `feature/multilingual-support`
**Initial HEAD:** `30f13db mb` (clean working tree)
**Status:** Implemented & Validated *(32/32 backend pytest passed; frontend validation recorded below; live Gemini audio test & live browser mic QA not executed in this turn)*

### Architecture Implemented
- **Backend transcription endpoint (`backend/app/api/v1/endpoints/assistant.py`):**
  - `POST /api/v1/assistant/transcribe` (requires `get_current_user()`, `get_request_id()`, separate bounded per-user transcription rate limiter).
  - Reads uploaded audio in 64 KB chunks up to `max_bytes` so oversized uploads are rejected with HTTP `413` before buffering unlimited bytes in memory.
  - Closes `UploadFile` deterministically in a `finally` block.
- **Audio validation & ephemeral service (`backend/app/services/assistant/transcription_service.py`):**
  - Strips codec parameters (e.g., `audio/webm;codecs=opus` → `audio/webm`) and checks against `SUPPORTED_AUDIO_MIME_TYPES` (`415` on unsupported MIME, even with spoofed filenames).
  - Defaults in `config.py` / `.env.example`: `GEMINI_ASSISTANT_MAX_AUDIO_MB=10`, `GEMINI_ASSISTANT_MAX_AUDIO_SECONDS=60`, `GEMINI_ASSISTANT_TRANSCRIBE_RATE_LIMIT_REQUESTS=15`, `GEMINI_ASSISTANT_TRANSCRIBE_RATE_LIMIT_WINDOW_SECONDS=60`.
  - Rejects empty / `< 128 bytes` / `< 0.5s` / `> 60s` / unsupported languages (`422`).
- **Gemini audio adapter (`backend/app/services/assistant/gemini_provider.py`):**
  - Added `transcribe_audio()` using `types.Part.from_bytes(data=audio_bytes, mime_type=mime_type)` and `client.models.generate_content(...)`.
  - Strict transcription-only system instruction: preserves spoken language (`en`, `hi` in Devanagari, `mr` in Devanagari), forbids translating or answering, preserves names/numbers/IDs.
  - Never logs raw audio bytes or full transcripts.
- **Privacy disclosure:**
  - Audio is **NOT** stored in PostgreSQL, permanent filesystem, or object storage.
  - Audio **IS** transmitted ephemerally to Google Gemini for speech-to-text transcription.
- **Frontend MediaRecorder UI:**
  - Created `frontend/src/components/assistant/use-audio-recorder.ts` with explicit click-to-record, feature detection, permission-denied/unavailable/unsupported handling, 60s auto-stop timer, `AbortController`, and full `MediaStreamTrack` cleanup on stop, cancel, and unmount.
  - Updated `frontend/src/services/vatasara-api.ts` (`transcribe` using `FormData` without overriding multipart boundary) and `frontend/src/types/api.ts`.
  - Updated `assistant-composer.tsx` & `assistant-panel.tsx`: visible recording indicator + timer + Stop/Cancel, uploading spinner, localized errors, and editable transcript insertion into the composer (**NEVER auto-sent**).
  - Added 16 localized voice strings across `types.ts`, `en.ts`, `hi.ts`, and `mr.ts`.

### Preserved Boundaries
- Zero TTS, audio playback, wake-word, or continuous listening added (**Step 5 NOT started**).
- Existing chat, farm-context, and deterministic `ai.py` endpoints remain untouched.

### Validation Results
- **Backend pytest:** `pytest tests/test_assistant_api.py tests/test_assistant_context.py tests/test_assistant_transcribe.py tests/test_ai_summaries_api.py tests/test_config.py -v` — **Pass** (`32 passed, 1 warning in 4.66s`).
- **Frontend `tsc`/`lint`/`build`:**
  - `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
  - `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
  - `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly)
  - `git diff --check`: **Pass** (exit `0`)
- **Live Gemini audio test & live browser microphone QA:** Not executed in this turn.

### Suggested Commit Message
`feat(assistant): add multilingual voice transcription`


---

## Step 5 of 5 — Multilingual Spoken Responses (TTS) & Final QA

**Date:** 2026-12-30
**Branch:** `feature/multilingual-support`
**Initial HEAD:** `73bf9f2 mn` (clean working tree)
**Status:** Implemented & Statically/Unit Validated *(41/41 backend pytest passed; frontend tsc/lint/build passed; live Gemini TTS & live browser audio QA not executed in this turn)*

### Architecture Implemented
- **Verified Gemini TTS capability (via official Gemini API docs MCP):**
  - Uses existing `GEMINI_API_KEY` and `google-genai` SDK via `client.interactions.create(...)` with `model="gemini-3.8-flash-lite-tts"`, `response_format={"type": "audio"}`, and `generation_config={"speech_config": [{"voice": "Kore"}]}`.
  - Supports English, Hindi, and Marathi with automatic input language detection and returns complete RIFF WAV (`audio/wav`) audio bytes on unary requests.
- **Backend TTS endpoint & service:**
  - `backend/app/core/config.py` & `backend/.env.example`: added `GEMINI_ASSISTANT_TTS_ENABLED` (`False` default), `GEMINI_ASSISTANT_TTS_MODEL` (`"gemini-3.8-flash-lite-tts"`), `GEMINI_ASSISTANT_TTS_VOICE` (`"Kore"`), `GEMINI_ASSISTANT_TTS_MAX_TEXT_LENGTH` (`1500`), `GEMINI_ASSISTANT_TTS_MAX_AUDIO_MB` (`10`), `GEMINI_ASSISTANT_TTS_RATE_LIMIT_REQUESTS` (`15`), `GEMINI_ASSISTANT_TTS_RATE_LIMIT_WINDOW_SECONDS` (`60`), and `is_assistant_tts_configured`.
  - `backend/app/schemas/assistant.py`: added `AssistantSpeakRequest` (`extra="forbid"`, `text`, `language: en | hi | mr`).
  - `backend/app/services/assistant/base.py`: extended `AssistantProvider` protocol with `synthesize_speech(...)`.
  - `backend/app/services/assistant/gemini_provider.py`: implemented `synthesize_speech(...)` with base64 validation and secret-safe error mapping.
  - `backend/app/services/assistant/speech_service.py`: validates flags/config, language, text bounds, dedicated per-user `BoundedUserRateLimiter`, non-empty audio, max byte size, and allowlisted playable audio MIME types.
  - `backend/app/api/v1/endpoints/assistant.py`: added `POST /api/v1/assistant/speak` returning binary `Response(content=audio_bytes, media_type=mime_type)` with `Cache-Control: no-store` and `X-Request-ID`.
  - `backend/app/services/assistant/__init__.py`: exported new speech helpers.
  - `backend/tests/test_assistant_speech.py`: covers `401`, `200` for `en`/`hi`/`mr` without DB queries, `422` validation (`fr`, whitespace, oversized text, extra fields), `503` disabled/missing config, `429` rate limit & quota, `504` timeout, secret-safe `503`/`502` errors, empty/invalid-MIME/oversized provider audio, and base64 decoding + SDK error sanitization.
- **Frontend opt-in playback UI:**
  - `frontend/src/types/api.ts`: added `AssistantSpeakRequest`.
  - `frontend/src/services/vatasara-api.ts`: added `vatasaraApi.assistant.speak(...)` using `responseType: "blob"` with `AbortSignal`.
  - `frontend/src/components/assistant/use-speech-playback.ts`: manages idle / generating / playing / paused / error states, single active stream, Blob URL caching & revocation, and cleanup on stop/unmount.
  - `frontend/src/components/assistant/assistant-message-list.tsx` & `assistant-panel.tsx`: stores `res.language` on each assistant message, renders Play / Pause / Resume / Stop controls **only on real assistant messages** (never user messages, loading, or error states), **never autoplays**, and stops playback when closing the panel.
  - `frontend/src/i18n/{types,translations/{en,hi,mr}}.ts`: added 11 localized playback keys (`speakPlay`, `speakGenerating`, `speakPause`, `speakResume`, `speakStop`, `speakPlaying`, `speakPaused`, `speakUnavailable`, `speakRateLimited`, `speakTimeout`, `speakFailed`).

### Preserved Boundaries
- Existing deterministic `backend/app/api/v1/endpoints/ai.py` and `backend/app/services/ai.py`: **untouched**.
- Zero DB migrations, zero persistent audio storage, zero autoplay, zero wake-word/continuous listening, zero write capabilities.

### Validation Results
- **Backend pytest:** `pytest tests/test_assistant_api.py tests/test_assistant_context.py tests/test_assistant_transcribe.py tests/test_assistant_speech.py tests/test_ai_summaries_api.py tests/test_config.py -v` — **Pass** (`41 passed, 1 warning in 5.31s`).
- **Frontend `tsc`/`lint`/`build`:**
  - `npx tsc --noEmit`: **Pass** (`TSC_EXIT:0`)
  - `npm run lint`: **Pass** (`LINT_EXIT:0`, zero warnings/errors)
  - `npm run build`: **Pass** (`BUILD_EXIT:0`, all 16 routes compiled cleanly; `frontend\.next` cleaned afterward)
  - `git diff --check`: **Pass** (exit `0`)
- **Live Gemini TTS API / Browser audio QA:** Not executed in this turn.

### Suggested Commit Message
`feat(assistant): add multilingual speech playback and final QA`
