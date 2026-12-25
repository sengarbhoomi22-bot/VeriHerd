# VeriHerd Backend

FastAPI backend for **VeriHerd – ReproCare 360** — ethical dairy welfare tracking,
reproductive records, recovery management, welfare intelligence, digital
passports, cooperative traceability, calf adoption and grounded AI summaries.

## Stack

- **Python 3.11+** (tested with Python 3.12)
- **FastAPI** + **Uvicorn**
- **Pydantic v2** + **Pydantic Settings**
- **SQLAlchemy 2.x** + **PostgreSQL** (`psycopg[binary]`)
- **Alembic** (database migrations)
- **Supabase Auth** (ES256 JWT verification via JWKS — no Supabase client library required at runtime)
- **Pytest** + **HTTPX** (testing)

## Prerequisites

- Python **3.11 or newer**
- A **PostgreSQL** database (local or hosted; Supabase Postgres works)
- A **Supabase project** for authentication. JWT verification uses the project's
  public JWKS endpoint (`https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json`)
  — no secret key is needed for token verification.
- No other external services, API keys, or paid dependencies are required for
  the Phase 1 backend.

## Local setup

From the `backend/` directory:

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
```

### Installing dependencies

Runtime dependencies only:

```bash
pip install -r requirements.txt
```

Development/test dependencies (runtime + pytest/httpx):

```bash
pip install -r requirements-dev.txt
```

### Reproducible (locked) installation

`requirements-lock.txt` pins every runtime **and** development dependency —
including all transitive dependencies — to exact versions with SHA-256 hashes.
It is generated for Python 3.11 and is the recommended installation path for
CI and deployments:

```bash
pip install -r requirements-lock.txt
```

To regenerate the lock after changing `requirements.txt` / `requirements-dev.txt`
(requires [`uv`](https://docs.astral.sh/uv/)):

```bash
uv pip compile requirements-dev.txt -o requirements-lock.txt --generate-hashes --python-version 3.11
```

### Environment configuration

Copy the template and fill in real values locally — **never commit `.env` or
real credentials**:

```bash
cp .env.example .env
```

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy PostgreSQL DSN, e.g. `postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME`. Required for migrations and all database-backed routes. |
| `SUPABASE_URL` | Supabase project URL (`https://<ref>.supabase.co`). Used to derive JWT issuer and JWKS URL. |
| `SUPABASE_JWT_ISSUER` | Optional `iss` override; defaults to `<SUPABASE_URL>/auth/v1`. |
| `SUPABASE_JWKS_URL` | Optional JWKS URL override; defaults to `<SUPABASE_URL>/auth/v1/.well-known/jwks.json`. Must be HTTPS. |
| `SUPABASE_JWT_AUDIENCE` | Expected `aud` claim (default `authenticated`). |
| `SUPABASE_JWT_ALGORITHMS` | Strictly `ES256` — any other value fails configuration validation. |
| `JWT_LEEWAY_SECONDS` | Clock-skew tolerance (default 10). |
| `JWT_JWKS_CACHE_SECONDS` / `JWT_JWKS_TIMEOUT_SECONDS` | JWKS cache TTL (default 300) and fetch timeout (default 5s). |
| `SUPABASE_ANON_KEY` / `SUPABASE_SERVICE_ROLE_KEY` / `SUPABASE_STORAGE_BUCKET` | `SUPABASE_ANON_KEY` is reported by `/api/v1/health`. `SUPABASE_SERVICE_ROLE_KEY` (server-side only) and `SUPABASE_STORAGE_BUCKET` power private media signed URLs in `app/services/media.py` (`503` if unset). |
| `ALLOWED_ORIGINS` | CORS allowlist (JSON array or comma-separated). Never use `*` with credentials in production. |
| `ENVIRONMENT` | Deployment environment label (`development`, `staging`, `production`). |
| `DEBUG` | FastAPI debug mode. **Defaults to `false`** — set `true` only for local development. |
| `APP_NAME`, `APP_VERSION`, `API_V1_PREFIX` | Service metadata and route prefix (defaults shown in `.env.example`). |

In production, inject secrets through the platform's secret manager rather than
committing `.env` files.

## Database migrations

All Alembic commands run from the `backend/` directory and read `DATABASE_URL`
from the environment / `.env` automatically — no credentials are stored in
`alembic.ini`.

```bash
# Apply all pending migrations to head (revision 0012)
alembic upgrade head

# Show current revision
alembic current

# Show migration heads (must report exactly one: 0012_m10_idempotency_keys)
alembic heads

# Show revision history
alembic history
```

**Apply migrations against the intended database before deploying new code.**

The migration history is a single linear chain `0001 → 0012`. `alembic/env.py`
contains a compatibility repair: revisions `0006`–`0009` have IDs longer than
Alembic's default `VARCHAR(32)` version column, so the environment registers a
PostgreSQL implementation whose `alembic_version.version_num` column is
`VARCHAR(64)` and idempotently widens any pre-existing narrower column before
migrating. Historical migration files are unchanged.

### Downgrades — read before running

```bash
alembic downgrade -1   # one revision
alembic downgrade base # everything
```

**Downgrades can permanently delete data. Never run them casually against a
production database.** Always take a backup first and prefer forward-fix
migrations for production incidents.

## Running the API

Local development (auto-reload):

```bash
uvicorn app.main:app --reload --port 8000
```

Production (no `--reload`; run behind a process manager / ASGI server such as
Uvicorn with multiple workers or a platform-managed runner):

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Set `ENVIRONMENT=production` and keep `DEBUG=false` for production deployments.

- Liveness (process up, no DB check): `GET /api/v1/health`
- Readiness (verifies PostgreSQL connectivity): `GET /api/v1/ready`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- OpenAPI schema: `http://127.0.0.1:8000/api/v1/openapi.json`

> The application starts and `/api/v1/health` responds even without
> `DATABASE_URL` or Supabase credentials; `/api/v1/ready` reports `503` until
> the database is reachable.

## Running tests

From `backend/` with dev dependencies installed:

```bash
# Full suite (PostgreSQL integration tests skip without TEST_DATABASE_URL)
pytest

# Only the real-PostgreSQL idempotency concurrency tests
TEST_DATABASE_URL="postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/DISPOSABLE_DB" \
    pytest tests/test_idempotency_postgres.py -m postgres
```

`TEST_DATABASE_URL` must point at a **disposable** PostgreSQL database — never
production or a shared Supabase database.

Migration sanity checks (against a disposable database):

```bash
alembic heads
alembic history
DATABASE_URL="postgresql+psycopg://.../DISPOSABLE_DB" alembic upgrade head
```

---

## Phase 2: Smart Shed CCTV Pipeline (Optional / Prototype)

> **Prototype defaults:** `SMART_SHED_ENABLED=false` by default (Smart Shed upload and processing endpoints return `503` unless explicitly enabled). `FEEDING`, `DRINKING`, and reproductive/estrus alerts remain **unimplemented/disabled**.

### Optional Smart Shed ML Dependencies

Install inside the Python 3.12 virtual environment to enable recorded-video animal detection and tracking:

```powershell
# CPU-only default (recommended if no NVIDIA GPU / CUDA is present)
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-smart-shed.txt
```

For CUDA-enabled GPUs, install the matching CUDA build of `torch` and `torchvision` from [pytorch.org](https://pytorch.org/get-started/locally/) before installing `requirements-smart-shed.txt`.

#### Model Weights & Custom Model Integration

- By default, `SMART_SHED_MODEL_WEIGHTS="yolo11n.pt"` is loaded lazily on the first processing job and reused across jobs (never reloaded per frame). Ultralytics downloads the lightweight `yolo11n.pt` checkpoint on first real inference if it is not already cached locally.
- **Note:** Never commit `*.pt` weight files or `backend/data/` artifacts to Git (both are excluded in `.gitignore`).
- **Integrating a future custom cattle + buffalo model:** Train/export an Ultralytics YOLO checkpoint (e.g., `models/cattle_buffalo_best.pt`) and update only your `.env`:
  ```dotenv
  SMART_SHED_MODEL_WEIGHTS="models/cattle_buffalo_best.pt"
  SMART_SHED_TARGET_CLASSES="0,1"
  ```
  No pipeline rewrite is required.

### Smart Shed Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `SMART_SHED_ENABLED` | `false` | Enables Smart Shed upload and processing endpoints (`503` when `false`). |
| `SMART_SHED_STORAGE_DIR` | `data/smart_shed` | Local storage root (`uploads/`, `metadata/`, `outputs/`, `jobs/`). |
| `SMART_SHED_MAX_UPLOAD_MB` | `100` | Maximum streamed upload size in MB. |
| `SMART_SHED_MAX_DURATION_SECONDS` | `300` | Maximum video duration in seconds. |
| `SMART_SHED_ALLOWED_EXTENSIONS` | `.mp4,.avi,.mov,.mkv` | Allowed video extensions (CSV or JSON list). |
| `SMART_SHED_MODEL_WEIGHTS` | `yolo11n.pt` | YOLO checkpoint path or model identifier. |
| `SMART_SHED_CONFIDENCE_THRESHOLD` | `0.25` | Minimum detection confidence `(0, 1]`. |
| `SMART_SHED_IOU_THRESHOLD` | `0.45` | NMS IoU threshold `(0, 1]`. |
| `SMART_SHED_FRAME_STRIDE` | `1` | Frame sampling interval (`1` = every frame). |
| `SMART_SHED_TRACKER_CONFIG` | `bytetrack.yaml` | ByteTrack tracker preset or YAML path. |
| `SMART_SHED_IMAGE_SIZE` | `640` | YOLO inference image size (`imgsz`). |
| `SMART_SHED_DEVICE` | `auto` | `auto` (uses CUDA if available, else CPU), `cpu`, or `cuda:0`. |
| `SMART_SHED_TARGET_CLASSES` | `19` | Allowed class IDs (`19` = COCO `cow`). |
| `SMART_SHED_PIPELINE_VERSION` | `0.3.0` | Version tag included in job summaries. |
| `SMART_SHED_BEHAVIOR_ENABLED` | `true` | Enables Task 5 behaviour recognition and timeline outputs. |
| `SMART_SHED_BEHAVIOR_CONFIDENCE_THRESHOLD` | `0.45` | Minimum confidence to emit non-`UNKNOWN` behaviour labels. |
| `SMART_SHED_BEHAVIOR_MIN_DURATION_SECONDS` | `1.0` | Minimum candidate duration before committing a transition. |
| `SMART_SHED_BEHAVIOR_SMOOTHING_WINDOW` | `5` | Bounded observation window for majority-vote smoothing. |
| `SMART_SHED_BEHAVIOR_MOVEMENT_THRESHOLD` | `0.05` | Normalized displacement speed threshold (frame-width/s) for `WALKING`. |
| `SMART_SHED_BEHAVIOR_INACTIVE_SECONDS` | `15.0` | Continuous low-motion visibility duration for `INACTIVE`. |
| `SMART_SHED_BEHAVIOR_MAX_GAP_SECONDS` | `2.0` | Max gap before closing a segment on occlusion/missing frames. |
| `SMART_SHED_BEHAVIOR_OVERLAY_ENABLED` | `true` | Renders behaviour labels onto annotated MP4 frames. |
| `SMART_SHED_BEHAVIOR_MODEL_PATH` | `""` | Optional trained Ultralytics classifier checkpoint path. |
| `SMART_SHED_FEEDING_ZONES` | `[]` | JSON list of normalized feeding zones (`0.0..1.0` coords). |
| `SMART_SHED_WATER_ZONES` | `[]` | JSON list of normalized water zones (`0.0..1.0` coords). |
| `SMART_SHED_WELFARE_MIN_DURATION_SECONDS` | `15.0` | Minimum observed duration for welfare assessment. |
| `SMART_SHED_WELFARE_MIN_KNOWN_PERCENT` | `60.0` | Minimum known-behaviour coverage % required for assessment. |
| `SMART_SHED_WELFARE_MIN_CONFIDENCE` | `0.50` | Minimum average confidence of known observations. |
| `SMART_SHED_WELFARE_MIN_OBSERVATIONS` | `10` | Minimum deduplicated observations per temporary track. |
| `SMART_SHED_WELFARE_MAX_GAP_SECONDS` | `2.0` | Max gap before closing an observation bout on missing data. |
| `SMART_SHED_WELFARE_ATTENTION_LYING_BOUT_SECONDS` | `300.0` | Prolonged reliable lying bout review threshold. |
| `SMART_SHED_WELFARE_ATTENTION_INACTIVE_SECONDS` | `180.0` | Sustained reliable inactivity review threshold. |
| `SMART_SHED_WELFARE_ALERT_MIN_CONFIDENCE` | `0.65` | Minimum confidence required to trigger `ATTENTION_REQUIRED`. |
| `SMART_SHED_WELFARE_SCORING_ENABLED` | `false` | Optional numerical scoring flag (kept off by default). |
| `SMART_SHED_WELFARE_SCORE_WEIGHTS` | JSON object | Configurable indicator weights when scoring is enabled. |

### Running the API

```powershell
# Enable Smart Shed endpoints for local testing
$env:SMART_SHED_ENABLED = "true"
uvicorn app.main:app --reload
```

- Health check: `http://127.0.0.1:8000/api/v1/health`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- OpenAPI JSON: `http://127.0.0.1:8000/api/v1/openapi.json`

### Smart Shed API Endpoints (Under `/api/v1/smart-shed`)

| Method & Path | Status | Purpose |
| --- | --- | --- |
| `POST /api/v1/smart-shed/videos/upload` | `201` | Upload and validate a recorded shed video (`farm_id` query param + `multipart/form-data`, `owner`/`farmer`/`veterinarian`). |
| `GET /api/v1/smart-shed/videos/{video_id}` | `200` | Retrieve validated metadata for an uploaded video. |
| `POST /api/v1/smart-shed/videos/{video_id}/process` | `202` | Queue background YOLO + ByteTrack detection/tracking job (optional JSON body overrides). |
| `GET /api/v1/smart-shed/jobs/{job_id}` | `200` | Poll job status (`pending`, `processing`, `completed`, `failed`) and structured summary. |
| `GET /api/v1/smart-shed/jobs/{job_id}/detections` | `200` | Paginated per-frame detections and temporary tracking IDs (`offset`, `limit`). |
| `GET /api/v1/smart-shed/jobs/{job_id}/output` | `200` | Stream/download the annotated MP4 output (`409` if not yet completed). |
| `GET /api/v1/smart-shed/jobs/{job_id}/behaviors` | `200` | Paginated behaviour observations (`offset`, `limit`, optional `track_id`). |
| `GET /api/v1/smart-shed/jobs/{job_id}/animals/{track_id}/timeline` | `200` | Ordered behaviour segments, transitions, and duration breakdown for one temporary track ID. |
| `GET /api/v1/smart-shed/jobs/{job_id}/analytics` | `200` | Video-level behaviour distribution, observed animal-time, transitions, and unknown %. |
| `GET /api/v1/smart-shed/animals/{track_id}/welfare` | `200` | Explainable welfare assessment for one temporary track ID (`job_id` query param required). |
| `GET /api/v1/smart-shed/jobs/{job_id}/welfare` | `200` | Explainable welfare assessments for all temporary tracks in a completed job. |
| `GET /api/v1/smart-shed/analytics/welfare` | `200` | Aggregate welfare status counts and evidence quality across authorized farm jobs (`farm_id`/`job_id` optional). |

#### Example Workflow

```powershell
# 1. Upload a recorded shed video
curl.exe -X POST "http://127.0.0.1:8000/api/v1/smart-shed/videos/upload" `
  -F "file=@sample_shed.mp4"

# 2. Start processing (replace <VIDEO_ID>)
curl.exe -X POST "http://127.0.0.1:8000/api/v1/smart-shed/videos/<VIDEO_ID>/process" `
  -H "Content-Type: application/json" `
  -d "{\"frame_stride\": 2}"

# 3. Poll status & summary (replace <JOB_ID>)
curl.exe "http://127.0.0.1:8000/api/v1/smart-shed/jobs/<JOB_ID>"

# 4. Download annotated video
curl.exe -o annotated.mp4 "http://127.0.0.1:8000/api/v1/smart-shed/jobs/<JOB_ID>/output"
```

Example completed job summary snippet:

```json
{
  "job_id": "11111111-1111-4111-8111-111111111111",
  "video_id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  "status": "completed",
  "output_available": true,
  "summary": {
    "output_video_path": "outputs/11111111-1111-4111-8111-111111111111/annotated.mp4",
    "video_duration_seconds": 12.0,
    "original_fps": 25.0,
    "resolution": "1280x720",
    "total_frames_processed": 300,
    "total_detections": 742,
    "unique_tracking_ids": 4,
    "average_confidence": 0.8124,
    "model_name": "yolo11n.pt",
    "device_used": "cpu",
    "video_codec": "mp4v"
  }
}
```

### Behaviour Recognition & Temporal Activity Monitoring (Task 5)

> **Non-diagnostic notice:** Behaviour observations are activity-monitoring indicators only. They are **not** veterinary diagnoses, disease detections, reproductive predictions, or welfare scores.

#### Architecture (`backend/app/services/smart_shed/`)
- **`behavior_zones.py`** — Resolution-independent normalized (`0.0..1.0`) feeding and water zone configuration, validation, and overlap scoring.
- **`behavior_features.py`** — Bounded per-`track_id` `MotionFeatureExtractor` computing normalized bbox center/size/pixel aspect ratio, step & window displacement, FPS/stride-normalized speed (`units/s`), heading angle, relative area change rate, continuous visibility, and occlusion gap resets.
- **`behavior_classifier.py`** — Replaceable `VisualBehaviorClassifier` protocol with a transparent `HeuristicBehaviorClassifier` baseline (`classification_method="heuristic"`) and `OptionalModelBehaviorClassifier` adapter (`classification_method="model"`) for future fine-tuned posture/behaviour weights.
- **`behavior_tracker.py`** — Per-track `TemporalBehaviorTracker` applying majority-vote smoothing, timestamp-based `min_duration_seconds` hysteresis, occlusion-gap segment closure, contiguous transition boundaries, and cross-job resets.
- **`behavior_timeline.py`** — Aggregates per-track `AnimalBehaviorTimeline` and video-level `VideoBehaviorAnalytics` (distinguishing `total_observed_animal_time_seconds` from wall-clock `video_duration_seconds`).

#### Supported Behaviour Categories
`STANDING`, `LYING`, `WALKING`, `FEEDING`, `DRINKING`, `INACTIVE`, and `UNKNOWN`.

- In **heuristic baseline mode** (when `SMART_SHED_BEHAVIOR_MODEL_PATH` is unset), proximity to a feeding or water zone **never** confirms `FEEDING` or `DRINKING` by itself — overlap is logged in `supporting_features` and noted honestly.
- Low detection confidence, small boxes, or ambiguous geometry return `UNKNOWN` instead of forcing a prediction.
- Every prediction keeps `confidence` separate from `evidence_quality` (`insufficient`, `low`, `moderate`, `high`).

#### Zone Configuration Example
```dotenv
SMART_SHED_FEEDING_ZONES='[{"zone_id":"feed-1","name":"Main Manger","zone_type":"feeding","x1":0.0,"y1":0.4,"x2":0.45,"y2":1.0}]'
SMART_SHED_WATER_ZONES='[{"zone_id":"water-1","name":"East Trough","zone_type":"water","x1":0.7,"y1":0.5,"x2":0.95,"y2":0.9}]'
```

#### Example Behaviour Timeline (`GET /api/v1/smart-shed/jobs/{job_id}/animals/1/timeline`)
Measured output from 40-frame CC BY 4.0 `BarnCam-01-06` verification (heuristic baseline — illustrative of API schema, **not** production accuracy):
```json
{
  "track_id": 1,
  "total_observed_duration_seconds": 7.8,
  "transition_count": 3,
  "classification_methods_used": ["heuristic"],
  "segments": [
    { "start_time_seconds": 0.0, "end_time_seconds": 3.6, "behavior": "LYING", "average_confidence": 0.585, "evidence_quality": "low" },
    { "start_time_seconds": 3.6, "end_time_seconds": 5.2, "behavior": "WALKING", "average_confidence": 0.445, "evidence_quality": "moderate" },
    { "start_time_seconds": 5.2, "end_time_seconds": 6.6, "behavior": "UNKNOWN", "average_confidence": 0.446, "evidence_quality": "insufficient" },
    { "start_time_seconds": 6.6, "end_time_seconds": 7.8, "behavior": "LYING", "average_confidence": 0.448, "evidence_quality": "insufficient" }
  ]
}
```

#### Future Learned Classifier Training & Attribution
- **Reference dataset:** Nilmini Pusweli, *Dataset for "A Computer Vision - based system for dairy cow behaviour monitoring in a barn environment"*, Zenodo (`https://doi.org/10.5281/zenodo.20426189`), **CC BY 4.0**.
- That dataset provides `LYING` (`class 0`, 5,456 boxes) and `STANDING` (`class 1`, 3,266 boxes) labels only — it does **not** label `WALKING`, `FEEDING`, `DRINKING`, or `INACTIVE`.
- **Important dataset viewpoint note:** Visual and dHash inspection confirmed the 11 `BarnCam-*` sequences originate from **2 physical fixed camera angles** (`BarnCam-01-01..07` overhead stalls at `1113×355`; `BarnCam-01-08..11` side alley at `496×286`). The original Roboflow `train/` and `valid/` folders leak all 11 sequences across both splits, so our pipeline ignores them and re-splits strictly by recording sequence.

### Lightweight Cattle Posture Classifier (Task 6.2)

Task 6.2 trains a lightweight `YOLO11n-cls` posture classifier (`LYING` vs `STANDING`) on padded individual cattle crops while keeping the Task 6.1 conservative heuristic (`heuristic_multifeature_v2`) as an automatic fallback.

#### Reproducible Pipeline (Windows CMD, from `backend\`)
```cmd
REM 1. Extract 10%-padded crops, run duplicate/near-duplicate checks, create sequence-grouped splits
.venv\Scripts\python.exe scripts\prepare_posture_dataset.py

REM 2. Train lightweight YOLO11n-cls on balanced TRAIN split only (VAL stays untouched)
.venv\Scripts\python.exe scripts\train_posture_classifier.py --epochs 12 --imgsz 160 --batch 64 --patience 4 --seed 42 --device cpu --workers 0 --oversample-ratio 1.0

REM 3. Calibrate abstention threshold on VAL only, then evaluate once on held-out TEST
.venv\Scripts\python.exe scripts\evaluate_posture_classifier.py --imgsz 160 --device cpu

REM 4. End-to-end validation on real 40-frame BarnCam-01-06 clip
.venv\Scripts\python.exe scripts\validate_posture_barncam.py --threshold 0.50 --allow-edge-clipped --tag t62_all
.venv\Scripts\python.exe scripts\validate_posture_barncam.py --threshold 0.85 --tag t62_val85
```

#### Sequence-Grouped Split (`backend/datasets/cattle_posture/splits.json`, gitignored)
- **Train (7 sequences, 434 images, 5,159 crops):** `BarnCam-01-01, 03, 04, 05, 07, 09, 10` (`3,285 LYING`, `1,874 STANDING`; balanced to `3,285 / 3,285` via hardlink oversampling in `ultralytics_balanced/train` only).
- **Val (2 sequences, 97 images, 1,117 crops — untouched):** `BarnCam-01-02, 08` (`702 LYING`, `415 STANDING`).
- **Held-out Test (2 sequences, 237 images, 2,444 crops — untouched):** `BarnCam-01-06, 11` (`1,468 LYING`, `976 STANDING`). `BarnCam-01-06` is the source of `barncam_real_cows.mp4`.
- **Leakage check:** `0` camera overlaps, `0` source image overlaps, `0` exact SHA-256 overlaps. `2` of `8,722` boxes were rejected (`1` `too_small_dimension`, `1` `degenerate_raw_bbox`).

#### Configuration
```dotenv
SMART_SHED_BEHAVIOR_MODEL_PATH="models/cattle_posture_best.pt"
SMART_SHED_BEHAVIOR_MODEL_CONFIDENCE_THRESHOLD=0.85
SMART_SHED_BEHAVIOR_MODEL_IMGSZ=160
SMART_SHED_BEHAVIOR_ABSTAIN_EDGE_CLIPPED=true
SMART_SHED_BEHAVIOR_CROP_PADDING=0.10
```
- **Model location (gitignored):** `backend/models/cattle_posture_best.pt` (`3.038 MB`, 1.53M params, Epoch 5 best checkpoint).
- **Lazy loading & fallback:** `OptionalModelBehaviorClassifier` loads weights once on first frame (`requires_crop = bool(model_path)`), caches in memory, and falls back to `HeuristicBehaviorClassifier` if weights are missing, corrupt, or fail at runtime.
- **Confidence thresholds:** Automated `val` `max macro_f1_over_all` optimum is `0.50` (`93.82%` val acc at `100%` coverage). The default `0.85` reflects a conservative `val`-curve abstention guard (`94.19%` val selective acc, `98.57%` val coverage) to reduce overconfident errors on partial or out-of-distribution crops. **Neither threshold is claimed to be scientifically validated across arbitrary farms.**

#### Held-Out Test Summary (`n=2,444` crops: `BarnCam-01-06`, `BarnCam-01-11`)
| Approach | Coverage | UNKNOWN % | Overall Acc | Selective Acc | Macro F1 | ST→LY | LY→ST |
|---|---:|---:|---:|---:|---:|---:|---:|
| Task 6.1 Heuristic v2 | 6.71% | 93.29% | 6.22% | 92.68% | 0.1168 | 0 | 12 |
| Task 6.2 `yolo11n-cls` (`thr=0.50`) | 100.0% | 0.0% | 97.87% | 97.87% | 0.9780 | 3 | 49 |
| Task 6.2 `yolo11n-cls` (`thr=0.50`, unclipped only) | 49.71% | 50.29% | 49.26% | 99.09% | 0.6705 | 0 | 11 |

#### Known Limitations (Task 6.2)
- **Two fixed barn viewpoints only:** High accuracy reflects generalization across unseen recording sequences from two HAMK dairy barn cameras — **not** guaranteed accuracy on new barns, camera angles, lighting, or **Indian cattle/buffalo breeds**.
- **Posture only (`LYING` / `STANDING`):** `FEEDING` and `DRINKING` remain **unsupported and unavailable** in Task 6 welfare assessments (`0` detections ⇒ `status="unavailable"`).
- **Upstream detector misses:** Standard COCO `yolo11n.pt` misses several lying stall cows behind metal rails and occasionally emits oversized boxes covering multiple stalls.
- **Not real-time / CPU-only:** Tested on Intel Core i5-8250U CPU (no CUDA GPU), ~`2.8–3.0 FPS` end-to-end on the 40-frame clip.
- **Not a diagnostic tool:** Posture predictions are monitoring indicators only and never diagnose disease, stress, or cruelty.

### Task 7: Welfare Validation & Evidence Reliability Audit

Run the reproducible reliability audit (writes `backend/models/task7_reliability_audit_report.json`, gitignored):
```cmd
.venv\Scripts\python.exe scripts\audit_welfare_reliability.py
```

#### Reliability Guarantees Verified & Hardened
- **Held-frame confidence & welfare evidence integrity:** When `TemporalBehaviorTracker` holds a prior label against a disagreeing raw prediction, `BehaviorObservation` sets `smoothed_held=True`, preserves `raw_confidence`/`raw_evidence_quality` separately, attributes segment-matching average confidence instead of the disagreeing frame's confidence, and caps `evidence_quality` at `low` (or `insufficient` for `UNKNOWN`). Inside `welfare_features.py`, **every** `smoothed_held=True` observation is treated strictly as `UNKNOWN` so held frames can never inflate known counts, `known_behavior_percent`, posture/inactivity durations, sustained bout lengths, `known_average_confidence`, `evidence.completeness_ratio`, or `ATTENTION_REQUIRED` eligibility (while keeping display smoothing intact in `behaviors.json`/`timelines.json`).
- **Default-config local smoke test (`BarnCam-01-06`, 40 frames, `thr=0.85`, `abstain_on_edge_clipped=true` — local smoke test only, not independent welfare validation):** `110` observations, `50.91%` smoothed `UNKNOWN` (`41.82%` raw `UNKNOWN`), `24` `smoothed_held`, `0` `LYING↔STANDING` transitions, `8/8 INSUFFICIENT_EVIDENCE`, `provisional_score=null`, `10.18s` (`3.93 FPS` standalone CPU — not real-time).
- **Per-observation alert confidence gate:** `welfare_assessment.py` now requires `alert_reliable_observation_count >= SMART_SHED_WELFARE_ALERT_MIN_RELIABLE_OBSERVATIONS` (default `3`, each meeting `alert_min_confidence`), closing the loophole where a single high-confidence observation could pull the mean above threshold over weaker frames.
- **Consistent heuristic-only alert guard:** Both prolonged `LYING` and sustained `INACTIVE` alerts now require non-heuristic (`model`-based) evidence before triggering `ATTENTION_REQUIRED`.
- **Softmax overconfidence finding:** Read-only confidence audit on the held-out test split (`n=2,444`) showed `52` errors with `p10=0.6617`, **`p50=0.8662`**, **`p90=0.9969`**, `max=1.0000` (vs `2,392` correct: `p10=0.9768`, `p50=0.9999`). A single confidence threshold alone cannot eliminate overconfident errors, so edge-clipping abstention, temporal smoothing, and multi-observation alert gates remain essential.
- **Scope boundary:** The Zenodo posture dataset provides `LYING`/`STANDING` labels only — it does **not** validate overall animal welfare, health, distress, feeding, drinking, unseen farms, or Indian cattle/buffalo breeds.

### Task 8: Feeding & Drinking Recognition Feasibility Status

**Status:** **Blocked before model training (DoD Path B).** `FEEDING` and `DRINKING` remain **unsupported and `unavailable`** in Task 6 welfare assessments (`0` confirmed observations ⇒ `status="unavailable"`). Proximity to a feeding or water zone never confirms either behaviour.

#### Supported vs Unsupported Behaviours
- **Model-supported (2-viewpoint dataset only):** `LYING`, `STANDING` (`backend/models/cattle_posture_best.pt`, CC BY 4.0 Zenodo `10.5281/zenodo.20426189`).
- **Heuristic activity descriptors (unvalidated):** `WALKING` (displacement speed), `INACTIVE` (sustained low motion; blocked from triggering heuristic-only `ATTENTION_REQUIRED`).
- **Abstention:** `UNKNOWN` (low confidence, edge clipping, tiny/occluded crops, missing head/muzzle evidence).
- **Unsupported / unavailable:** `FEEDING`, `DRINKING` (no verified head/muzzle-interaction dataset with proximity-without-interaction hard negatives and leak-free grouping on Indian dairy sheds).

#### Candidate Dataset Audit Summary
- **`CattleBehaviours6`** (`10.5281/zenodo.23064957`, **CC BY 4.0**, 332.83 MB, *AgriEngineering* 2026) — inspected locally (gitignored). Contains 1,905 real 5 FPS cow-cropped clips (`feeding`: 399, `drinking`: 243, `standing-ruminating`: 446, `standing-self-grooming`: 352, `lying-ruminating`: 294, `lying-self-grooming`: 175). **Not used for training** because: (1) background shortcut risk (every inspected `feeding`/`drinking` clip shows the feed rail or trough with no `standing-near-feed/water-not-interacting` hard negatives), (2) anonymous clip filenames (`00001.mp4`...) omit camera/cow/session IDs so leak-free grouped splitting cannot be verified, (3) visual spot-check found posture label noise in grooming folders, (4) single UK Holstein-Friesian farm only, no head/muzzle keypoints.
- **`MmCows`** (`neis-lab/mmcows`, **CC BY-NC 4.0** data / MIT code, 20 GB `visual_data.zip`, 13 GB `cropped_bboxes.zip`) — strongest future research benchmark (`Feeding head up` vs `Feeding head down`, `Drinking`, cow IDs, multi-view bboxes), **blocked for now** by size and non-commercial `CC BY-NC 4.0` license.
- **`CVB`** (`arXiv:2305.16555`, 502 grazing clips) — pasture domain (not indoor shed CCTV) and no verified license file on GitHub.
- **`Japanese Black Beef Cow`** (Zenodo, **CC BY-NC-ND 4.0**) — non-commercial, no derivatives; primarily neck-accelerometer sensor data (6 cows).
- **Local `CowAnalysis_Dataset.zip`** (`10.5281/zenodo.20426189`, **CC BY 4.0**) — `LYING`/`STANDING` only (0 feeding/drinking labels).

#### Future Requirement to Enable `FEEDING` / `DRINKING`
Collect shed CCTV clips across **multiple Indian dairy barns, cameras, and cattle/buffalo breeds** with: (1) camera, cow, and recording-session IDs for leak-free grouped splits, (2) explicit **hard negatives** (`standing-at-feed-bunk-not-feeding`, `standing-at-water-trough-not-drinking`), (3) head/muzzle visibility and interaction annotations (plus feed-bunk/trough polygons), and (4) minimum temporal bout evaluation with `UNKNOWN` abstention when heads are occluded.

### Reproductive Health Monitoring: Feasibility Assessment

> **Core conclusion `[Proposed design decision]`:** **Do NOT enable CCTV-only reproductive or estrus alerts on VeriHerd.** Existing Smart Shed code supports short-clip `LYING`/`STANDING` posture monitoring with temporary tracking IDs only. CCTV cannot confirm pregnancy, infertility, conception, abortion, uterine infection, or reproductive disorders, and must never trigger automated breeding or hormonal-treatment recommendations.

#### 1. Problem and Potential Value
- Timely detection of estrus (heat) and accurate lifetime reproductive records reduce missed breeding windows, delayed calving intervals, and unnecessary interventions. `[Established evidence]`
- In high-producing dairy cattle, traditional visual observation misses a substantial share of ovulations (e.g., only `56%` of ovulating lactating Holsteins observed standing during four 30-min/day checks; Mayo et al., 2019). `[Established evidence]`
- In water buffaloes (*Bubalus bubalis*), field estrus detection is severely limited by weak or nocturnal expression, seasonal effects, and silent estrus (Ravinder et al., 2016; Shashikumar et al., 2018). `[Established evidence]`

#### 2. Observable Behaviour Evidence
- **Standing-to-be-mounted (primary visual sign in cattle):** Requires an unobstructed side or diagonal-overhead view showing both animals' spines and weight-bearing stance. Single events are insufficient; social dominance, crowding, or slippery footing can cause false positives. `[Established evidence]`
- **Active mounting attempts:** Lower specificity than standing-to-be-mounted; frequently reflects dominance or crowding. `[Established evidence]`
- **Elevated walking / restlessness & altered lying time:** Nonspecific secondary indicators that require a **multi-day baseline for the exact same animal**. Even across commercial leg sensors on the same cows, Mayo et al. (2019) observed opposite daily lying-time shifts on estrus day (`−24.6%` IceQube vs `+15.5%` AfiAct Pedometer Plus vs `+33.1%` Track a Cow). `[Established evidence]`
- **Chin-resting / trailing / sniffing:** Supportive secondary social cues only; low standalone specificity. `[Limited research evidence]`
- **Cervical mucus, vulvar swelling, vocalization:** Not reliably observable via standard shed CCTV; dark skin pigmentation in buffaloes further reduces visual visibility. `[Established evidence]`
- **Tethered housing & buffalo silent heat:** Tethering physically prevents mounting, walking, and social interactions. Homosexual mounting is uncommon in buffaloes without a teaser bull. `[Established evidence]`

#### 3. Verified Research Findings
- **Mayo et al. (2019), *J. Dairy Sci.* 102(3):2645–2656** (`n=109` synchronized lactating Holstein cows; reference standard: blood plasma progesterone): Only **`56%`** of ovulating cows were observed standing visually (4×30 min/day). Commercial precision dairy monitoring technologies showed **`+69%` to `+170%`** activity/motion increases and **`−2%` to `−16%`** rumination-time decreases on estrus day; reticulorumen, vaginal, and ear-skin temperatures did not differ significantly. Four of six alert-reporting systems detected **`15%–35%` more cows** than 4×/day visual checks. `[Established evidence]`
- **Chanvallon et al. (2014), *Theriogenology* 82(5):734–741** (`n=63` lactating Holstein cows, `179` estrus periods; reference standard: twice-weekly milk progesterone): **Sensitivity / PPV** were **`71% / 71%`** (Afitag pedometer), **`62% / 84%`** (Heatime-RuminAct), **`61% / 67%`** (HeatPhone algo 1), and **`62% / 87%`** (HeatPhone algo 2). Performance was significantly poorer at first postpartum ovulation than subsequent ovulations (`P < 0.05`). Note: **sensitivity** and **PPV** are distinct from overall accuracy or vendor headline rates. `[Established evidence]`
- **Bretzinger et al. (2024), *Animals* 14(21):3145** (`n=852` lactating Holstein cows across 4 commercial herds; reference standard: blood progesterone `> 1.0 ng/mL`): Evaluated four wearable systems for **identifying anovulatory cows in early lactation (7–60 DIM)** via absence of estrus alerts (distinct from single-cycle estrus-event detection). Performance varied widely across systems — Smartbow (`acc=77.6%`, `Se=26.8%`, `Sp=89.3%`, `PPV=36.7%`), Heatime (`acc=79.2%`, `Se=63.6%`, `Sp=83.6%`, `PPV=52.8%`), DelPro (`acc=47.2%`, `Se=78.8%`, `Sp=41.5%`, `PPV=19.5%`), CowManager (`acc=80.5%`, `Se=23.7%`, `Sp=92.7%`, `PPV=39.1%`). `[Established evidence]`
- **Iqbal et al. (2021), *Animals* 11(9):2724** (`n=48` grazing dairy cows, 36 days): Validated **AfiCollar** accelerometer collar *behaviour time budgets* (not estrus alerts) against visual observation: grazing `r = 0.91`, `CCC = 0.71`, `R² = 0.83`; rumination `r = 0.89`, `CCC = 0.80`, `R² = 0.78`. `[Established evidence]`
- **Roelofs et al. (2017), *Theriogenology* 93:12–15** (`56` pasture cows / `95` estrus periods; `65` indoor cows / `138` estrus periods vs milk progesterone): Found no overall sensitivity, PPV, or specificity difference between pasture and indoor periods for Nedap Smarttag Leg and Neck. `[Established evidence]`
- **Arıkan et al. (2023), *Sensors* 23(24):9795** (cascade YOLOv5 mounting + ROI + cow ID study): Measured **frame-level mounting detection** (not physiological estrus detection), reporting `99%` mounting-behaviour detection accuracy, `98%` ROI accuracy, and `94%` mounting-couple detection accuracy. **Caveat:** Mounting detection ≠ estrus detection; controlled vision setup, **not** sensitivity/specificity against progesterone or multi-farm Indian shed CCTV. `[Limited research evidence]`
- **Bruinjé et al. (2025), *JDS Communications* 6(2):267–271** (`158,961` in-line milk progesterone records from DeLaval Herd Navigator, `4,353` AI events): Among nonpregnant cows, `85%` returned to estrus before day 30 post-AI (`5%` by d 17, `64%` d 18–24, `16%` d 25–30, `15%` d 31–55). Demonstrates biological confirmation power beyond CCTV. `[Established evidence]`
- **Ravinder et al. (2016), *Theriogenology* 86(5):1147–1155** (`n=8` Murrah buffaloes, 450 saliva samples; saliva-ferning study) & **Shashikumar et al. (2018), *Theriogenology* 110:52–60** (`n=19` buffaloes, 38 cycles; salivary-proteomics study): Background sections of these abstracts cite `~50%` undetected field estrus events and `29%` silent-estrus incidence in buffaloes (background literature figures, not measured outcomes of those small biochemical trials). *(A broader unverified `15%–73%` secondary range from earlier drafts remains excluded pending a primary pooled DOI.)* `[Limited research evidence]`

#### 4. Dataset Availability and Licences
No verified, publicly downloadable **multi-farm Indian cattle/buffalo estrus video dataset** with permanent IDs, camera/session splits, and non-estrus dominance hard negatives currently exists.
- **`MOUNT-Cattle`** (Hugging Face: `eelianafang/MOUNT-Cattle`, *FSMC-Pose*, `arXiv:2603.16596`, CVPR 2026 Findings) — Hugging Face YAML metadata lists **`mit`**, **but** the dataset README still contains the unfilled placeholder *"Please specify the dataset license here"*, the `FSMC-Pose` code repo carries `Apache-2.0`, and the Hugging Face archive bundles `NWAFU-Cattle` images without verified upstream image-redistribution permissions. **Commercial use is therefore UNVERIFIED.** Verified contents via HF API: `4,292` files, `1,176` mounting instances, COCO bounding boxes + 16 skeletal keypoints, train/val/test JSONL splits. **Limitations:** Still-image mounting-pose dataset (not estrus-event video); permanent cow IDs, farm/camera/session metadata, non-estrus crowding hard negatives, nighttime IR coverage, and Indian breeds/buffaloes are **not verified**. **Suitability:** Reference for future mounting-*posture* research prototyping only, **not** commercial training or estrus validation. `[Limited research evidence]`
- **`Cow-YOLO` dataset** (cited in Li et al., 2024, `10.25165/j.ijabe.20241703.8153`) — public download and licence **not verified** during this audit.
- **Local `CowAnalysis_Dataset.zip`** (`10.5281/zenodo.20426189`, CC BY 4.0) — `LYING`/`STANDING` only (`0` mounting/estrus labels).
- **Local `CattleBehaviours6.zip`** (`10.5281/zenodo.23064957`, CC BY 4.0) — 6 indoor classes (`feeding`, `drinking`, grooming, ruminating); `0` mounting/estrus labels.
- **Public buffalo mounting/estrus CCTV dataset:** None verified as publicly downloadable with clear commercial licence.

#### 5. Comparison of Monitoring Approaches
| Approach | Sensing Technology | What It Measures | Evidence / Caveat |
|---|---|---|---|
| **Manual visual observation** | Human eyes | Standing heat, mounting, mucus, restlessness | `[Established evidence]` High specificity when standing heat is directly seen, but low detection rate (`56%` of ovulating Holsteins in Mayo et al., 2019); labour-heavy; misses nocturnal heats. |
| **CCTV / computer vision** | Fixed RGB/IR cameras | Mounting-like overlap, posture, group alley movement | `[Limited research evidence]` Vulnerable to occlusion, crowding, IR night degradation, dominance false positives, tethered housing, and missing permanent cow ID. |
| **Activity collars / pedometers** | Wearable 3-axis accelerometers (*e.g., Nedap SmartTag, AfiAct, SenseHub/SCR*) | 24/7 motion/step counts & lying shifts | `[Established evidence]` **Wearable sensors — NOT CCTV.** Real-world sensitivity `~61–71%` (Chanvallon et al., 2014) up to `15–35%` more cows than 4×/day visual checks (Mayo et al., 2019). |
| **Rumination monitoring** | Neck/ear accelerometers or microphones | Daily chewing/rumination minutes | `[Established evidence]` Correlates well with VO (`r=0.89`, Iqbal et al., 2021); drops `−2%` to `−16%` on estrus day (Mayo et al., 2019). |
| **Combined sensor systems** | Activity + rumination ± in-line milk P4 (*e.g., SenseHub, Afimilk, DeLaval DelPro / Herd Navigator*) | Multi-signal estrus/cyclicity alerts | `[Established evidence]` Strongest automated alert evidence — *vendor brochures often quote best-case herds `[Vendor-reported claims]`*; independent trials still show variation across herds (Bretzinger et al., 2024). |
| **Veterinary exam & records** | Palpation, ultrasound, blood/milk progesterone (P4) | Actual ovulation, pregnancy, cysts, infection | `[Established evidence]` Clinical reference standard. Required to confirm pregnancy, infertility, abortion, or prescribe treatment. |

#### 6. Current Architecture Capabilities and Gaps
Verified directly against `backend/app/`:
- **Implemented (currently active):** `detector.py` (COCO `yolo11n.pt` class `cow` + temporary ByteTrack IDs), `behavior_classifier.py` (`LYING`/`STANDING` via `cattle_posture_best.pt` on 2 fixed UK viewpoints, heuristic fallback), `behavior_tracker.py` & `behavior_timeline.py` (per-track smoothing, `smoothed_held` isolation), `welfare_assessment.py` (evidence-quality gates, `INSUFFICIENT_EVIDENCE`, scoring disabled), `jobs.py` & `storage.py` (local JSON job store, `SMART_SHED_MAX_DURATION_SECONDS=300`), 12 `/api/v1/smart-shed/*` routes. **Zero reproductive/estrus features are implemented or enabled.**
- **Phase 1 integration note:** Persistent PostgreSQL ORM models (`32` tables, Alembic `0001`–`0012`) **are** implemented in `app/models/` and `app/repositories/`, including permanent `Animal.id` records for Phase 1 clinical tracking. However, **Smart Shed CCTV still does not link** temporary ByteTrack `track_id`s to permanent `Animal.id` rows, and Sections 7, 9, and 10 below describe **proposed future CCTV design**, not active CV features.
- **Gap blocking CCTV reproductive monitoring:**
  1. Temporary ByteTrack IDs are not linked to permanent `Animal.id` records (they reset per video job).
  2. No multi-day per-animal baseline storage (max 300s local JSON clips).
  3. No mounting, chin-resting, or cow-to-cow interaction model/labels (`LYING`/`STANDING` only).
  4. No night/IR validation or buffalo detection class (`cow` only).
  5. CPU-only prototype (`~2.8–3.9 FPS` standalone — not 24/7 real-time).

#### 7. Proposed Responsible Feature Scope `[Proposed design decision]`
**Future-only descriptive reproductive-behaviour observation log** (not enabled today):
- Records *observed events only* (timestamps, video/frame reference, visibility quality, confidence, temporary vs verified-permanent ID link).
- Explicitly distinguishes `UNKNOWN` / occluded / missing footage from *"no event observed"*.
- Requires **verified permanent animal identity** before any longitudinal comparison across sessions.
- Requires human or veterinary review before any action; **never** recommends AI timing, hormonal protocols, or diagnoses.

#### 8. Ethical, Technical, and Operational Risks
- False positives could lead to mistimed AI, unnecessary hormonal treatments, or animal stress/injury.
- Treating temporary ByteTrack IDs as permanent identities corrupts lifetime reproductive histories.
- Misinterpreting tethered animals or silent-heat buffaloes as "not cycling" risks improper culling or treatment.
- Crowding/night/IR occlusions silently produce missing detections unless explicitly surfaced as `UNKNOWN`.

#### 9. Recommendation and Prerequisites `[Proposed design decision]`
Keep **all CCTV reproductive/estrus alerts disabled**. Mandatory prerequisites before implementing even a descriptive observation log:
1. Persistent database schema with **verified permanent animal ID** (RFID/ear-tag/collar or audited re-ID).
2. Continuous multi-day time-series storage with per-animal baseline tracking (≥ 14–21 days).
3. Multi-farm Indian cattle and buffalo CCTV validation dataset (day + IR night, free-stall vs tethered) with farm/camera/animal-grouped splits and non-estrus crowding/dominance hard negatives.
4. Veterinary-reviewed UI copy prohibiting diagnostic or hormone-prescribing language.

#### 10. Data Collection and Validation Plan `[Proposed design decision]`
- Capture continuous multi-view clips (incl. IR night) across ≥ 3–5 Indian dairy farms covering Gir/Sahiwal/HF-cross cattle and Murrah/Mehsana buffaloes.
- Annotate `standing_to_be_mounted`, `mounting_attempt`, `chin_resting`, `non_estrus_social_crowding` (hard negative), `tethered_unobservable`, and `UNKNOWN` (occluded/low-light) with `farm_id`, `camera_id`, `session_id`, and verified `animal_id`.
- Evaluate strictly with **farm/animal-grouped splits** against veterinary/progesterone reference standards, reporting **sensitivity, specificity, PPV, NPV, `UNKNOWN` coverage, and per-farm results separately**.

#### 11. Complete References
1. Mayo, L. M., Silvia, W. J., Ray, D. L., Jones, B. W., Stone, A. E., Tsai, I. C., Clark, J. D., Bewley, J. M., & Heersche, G. Jr. (2019). *Automated estrous detection using multiple commercial precision dairy monitoring technologies in synchronized dairy cows.* Journal of Dairy Science, 102(3), 2645–2656. https://doi.org/10.3168/jds.2018-14738
2. Chanvallon, A., Coyral-Castel, S., Gatien, J., Lamy, J.-M., Ribaud, D., et al. (2014). *Comparison of three devices for the automated detection of estrus in dairy cows.* Theriogenology, 82(5), 734–741. https://doi.org/10.1016/j.theriogenology.2014.06.010
3. Bretzinger, L. F., Hölper, M., Tippenhauer, C. M., Plenio, J.-L., Madureira, A., et al. (2024). *Evaluation of Four Different Automated Activity Monitoring Systems to Identify Anovulatory Cows in Early Lactation.* Animals, 14(21), 3145. https://doi.org/10.3390/ani14213145
4. Iqbal, M. W., Draganova, I., Morel, P. C. H., & Morris, S. T. (2021). *Validation of an Accelerometer Sensor-Based Collar for Monitoring Grazing and Rumination Behaviours in Grazing Dairy Cows.* Animals, 11(9), 2724. https://doi.org/10.3390/ani11092724
5. Roelofs, J. B., Krijnen, C., & van Erp-van der Kooij, E. (2017). *The effect of housing condition on the performance of two types of activity meters to detect estrus in dairy cows.* Theriogenology, 93, 12–15. https://doi.org/10.1016/j.theriogenology.2017.01.037
6. Bruinjé, T. C., Ambrose, D. J., & LeBlanc, S. J. (2025). *In-line milk progesterone monitoring as a tool for precision reproductive management.* JDS Communications, 6(2), 267–271. https://doi.org/10.3168/jdsc.2024-0649
7. Arıkan, İ., Ayav, T., Seçkin, A. Ç., & Soygazi, F. (2023). *Estrus Detection and Dairy Cow Identification with Cascade Deep Learning for Augmented Reality-Ready Livestock Farming.* Sensors, 23(24), 9795. https://doi.org/10.3390/s23249795
8. Li, D., Wang, J., Zhang, Z., Dai, B., Zhao, K., et al. (2024). *Cow-YOLO: Automatic cow mounting detection based on non-local CSPDarknet53 and multiscale neck.* Int. J. Agric. & Biol. Eng., 17(3), 193–202. https://doi.org/10.25165/j.ijabe.20241703.8153
9. Ravinder, R., Kaipa, O., Baddela, V. S., Singhal Sinha, E., Singh, P., et al. (2016). *Saliva ferning, an unorthodox estrus detection method in water buffaloes (Bubalus bubalis).* Theriogenology, 86(5), 1147–1155. https://doi.org/10.1016/j.theriogenology.2016.04.004
10. Shashikumar, N. G., Baithalu, R. K., Bathla, S., Ali, S. A., Rawat, P., et al. (2018). *Global proteomic analysis of water buffalo (Bubalus bubalis) saliva at different stages of estrous cycle using high throughput mass spectrometry.* Theriogenology, 110, 52–60. https://doi.org/10.1016/j.theriogenology.2017.12.046
11. `MOUNT-Cattle` dataset / *FSMC-Pose* (2026, CVPR 2026 Findings; HF tag `mit`, README license placeholder, commercial use **unverified**). https://huggingface.co/datasets/eelianafang/MOUNT-Cattle | https://arxiv.org/abs/2603.16596

### Evidence-Based Welfare Assessment Engine (Task 6)

> **Critical design principle:** VeriHerd never confuses **absence of evidence** with **evidence of poor welfare**. Animals with short, low-confidence, or mostly unknown observations always receive `INSUFFICIENT_EVIDENCE` with `provisional_score: null` — never an artificially low score. This is a monitoring and decision-support service, **not** a veterinary diagnostic tool.

#### Architecture (`backend/app/services/smart_shed/`)
Completely independent of OpenCV/YOLO video processing:
- **`welfare_features.py`** — Deterministic sorting, deduplication of overlapping/duplicate timestamps, invalid-timestamp skipping, and gap-aware bout aggregation (`> max_gap_seconds` closes bouts so missing time is never counted as inactivity).
- **`welfare_confidence.py`** — Evaluates duration, observation count, known-behaviour coverage, confidence, and method provenance (`heuristic`-only is capped at `moderate`). Enforces a stricter gate (`is_sufficient_for_alert`) before any alert can fire.
- **`welfare_assessment.py`** — Evaluates 6 indicators (`resting_pattern`, `movement_pattern`, `feeding_activity`, `drinking_activity`, `inactivity`, `observation_reliability`) and assigns `INSUFFICIENT_EVIDENCE`, `OBSERVATIONS_AVAILABLE`, or `ATTENTION_REQUIRED`. Numerical scoring is **disabled by default** (`SMART_SHED_WELFARE_SCORING_ENABLED=false`) because Task 5 behaviour classifications are not yet ground-truth validated across all categories.
- **`welfare_explanations.py`** — Produces factual, non-diagnostic explanations and recommended observation/human-review actions grounded strictly in recorded observations.

#### Optional Scoring Formula (Disabled by Default)
When explicitly enabled (`enable_scoring=true`) and `status != "INSUFFICIENT_EVIDENCE"`, weights from `SMART_SHED_WELFARE_SCORE_WEIGHTS` are **re-normalized across available indicators only** (`within_observed_norm=80`, `monitor=65`, `attention_required=40`). Unavailable indicators and `UNKNOWN` observations are never penalized.

#### Example Response (`GET /api/v1/smart-shed/animals/1/welfare?job_id=<JOB_ID>`)
```json
{
  "track_id": 1,
  "status": "INSUFFICIENT_EVIDENCE",
  "scoring_enabled": false,
  "provisional_score": null,
  "total_observed_duration_seconds": 7.8,
  "known_behavior_percent": 30.0,
  "evidence": {
    "evidence_quality": "insufficient",
    "is_sufficient_for_assessment": false,
    "is_sufficient_for_alert": false
  },
  "insufficiency_reasons": [
    "Observation duration is too short (7.8s observed; minimum 15.0s required)."
  ],
  "recommended_action": "Extend the recorded observation window, improve shed camera angle or lighting, or perform a brief human visual check before drawing conclusions."
}
```

### Current Limitations (Prototype Stage)

- **COCO class limitation:** Standard pretrained YOLO weights detect class `19` (`cow`) only. They do **not** contain a dedicated buffalo class or Indian cattle breed classes. Buffaloes must not be assumed accurately detected until a custom cattle+buffalo model is trained.
- **Temporary tracking IDs:** ByteTrack IDs (`Cow #1`, `Cow #2`) are video-specific estimates, not permanent animal identities. `unique_tracking_ids` may exceed the true animal count due to occlusion or ID switches, and `total_detections` counts bounding boxes across frames.
- **No clinical/diagnostic outputs:** This pipeline outputs detection, temporary tracking, posture/behaviour monitoring indicators (`LYING`/`STANDING` via Task 6.2 model; heuristic fallback otherwise), and evidence-based welfare monitoring status — **no** breed ID, disease diagnosis, mastitis detection, reproductive prediction, or scientifically validated welfare scoring.
- **Local job store:** Job states are persisted as JSON files under `SMART_SHED_STORAGE_DIR/jobs/` and executed sequentially in FastAPI's in-process threadpool under a processing lock. Pending jobs are not resumed across server restarts.
- **Browser video codec:** Without `ffmpeg` on `PATH`, annotated videos use OpenCV's `mp4v` codec (valid MP4 for download/desktop playback; some browsers require H.264 for inline `<video>` rendering). When `ffmpeg` is installed, the pipeline automatically transcodes to H.264 (`yuv420p` + `+faststart`).
  - **Installing FFmpeg on Windows:**
    ```powershell
    winget install --id Gyan.FFmpeg -e
    # or using Chocolatey:
    choco install ffmpeg -y
    ```
    Restart your terminal after installation so `ffmpeg` is available on `PATH`.
- **OpenCV packaging note:** `ultralytics` declares `opencv-python` as a direct dependency (not `opencv-python-headless`). `requirements-smart-shed.txt` pins a single `opencv-python>=4.10.0,<4.12.0` package to prevent duplicate overlapping `cv2` distributions.
- **Authentication & Tenant Isolation:** All 12 Smart Shed routes enforce Supabase ES256 JWT authentication (`get_current_user`) and farm-level membership isolation (`owner`/`farmer`/`veterinarian` for upload/process; any active farm member for reads; `404` for non-members or legacy unscoped artifacts). Storage remains local JSON/filesystem (`SMART_SHED_ENABLED=false` by default).
