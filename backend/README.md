# VeriHerd Backend

FastAPI backend foundation and Phase 2 Smart Shed recorded-video detection & tracking prototype for **VeriHerd – ReproCare 360**.

## Stack

- **Python 3.11+** (recommended & verified on **Python 3.12.10**)
- **FastAPI** + **Uvicorn** + **python-multipart**
- **Pydantic v2** + **Pydantic Settings**
- **SQLAlchemy 2.x** + **PostgreSQL** (`psycopg[binary]`)
- **Alembic** (database migrations placeholder)
- **Supabase** (planned authentication and file storage)
- **ReportLab** (planned PDF Digital Welfare Passport generation)
- **Pytest** + **HTTPX** (testing)
- **Optional Smart Shed ML Stack (`requirements-smart-shed.txt`):** OpenCV (`opencv-python`), PyTorch, Torchvision, Ultralytics YOLO (YOLO11n), ByteTrack (`lap`)

## Local Setup

From the `backend/` directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Optionally copy the environment template:

```powershell
Copy-Item .env.example .env
```

> The core API starts and passes health-check tests even without `DATABASE_URL`, Supabase credentials, or ML dependencies installed.

## Optional Smart Shed ML Dependencies

Install inside the Python 3.12 virtual environment to enable recorded-video animal detection and tracking:

```powershell
# CPU-only default (recommended if no NVIDIA GPU / CUDA is present)
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-smart-shed.txt
```

For CUDA-enabled GPUs, install the matching CUDA build of `torch` and `torchvision` from [pytorch.org](https://pytorch.org/get-started/locally/) before installing `requirements-smart-shed.txt`.

### Model Weights & Custom Model Integration

- By default, `SMART_SHED_MODEL_WEIGHTS="yolo11n.pt"` is loaded lazily on the first processing job and reused across jobs (never reloaded per frame). Ultralytics downloads the lightweight `yolo11n.pt` checkpoint on first real inference if it is not already cached locally.
- **Note:** Never commit `*.pt` weight files or `backend/data/` artifacts to Git (both are excluded in `.gitignore`).
- **Integrating a future custom cattle + buffalo model:** Train/export an Ultralytics YOLO checkpoint (e.g., `models/cattle_buffalo_best.pt`) and update only your `.env`:
  ```dotenv
  SMART_SHED_MODEL_WEIGHTS="models/cattle_buffalo_best.pt"
  SMART_SHED_TARGET_CLASSES="0,1"
  ```
  No pipeline rewrite is required.

## Smart Shed Environment Variables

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

## Running the API

```powershell
# Enable Smart Shed endpoints for local testing
$env:SMART_SHED_ENABLED = "true"
uvicorn app.main:app --reload
```

- Health check: `http://127.0.0.1:8000/api/v1/health`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- OpenAPI JSON: `http://127.0.0.1:8000/api/v1/openapi.json`

## Smart Shed API Endpoints (Under `/api/v1/smart-shed`)

| Method & Path | Status | Purpose |
| --- | --- | --- |
| `POST /api/v1/smart-shed/videos/upload` | `201` | Upload and validate a recorded shed video (`multipart/form-data`). |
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
| `GET /api/v1/smart-shed/analytics/welfare` | `200` | Aggregate welfare status counts and evidence quality across jobs. |

### Example Workflow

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

## Behaviour Recognition & Temporal Activity Monitoring (Task 5)

> **Non-diagnostic notice:** Behaviour observations are activity-monitoring indicators only. They are **not** veterinary diagnoses, disease detections, reproductive predictions, or welfare scores.

### Architecture (`backend/app/services/smart_shed/`)
- **`behavior_zones.py`** — Resolution-independent normalized (`0.0..1.0`) feeding and water zone configuration, validation, and overlap scoring.
- **`behavior_features.py`** — Bounded per-`track_id` `MotionFeatureExtractor` computing normalized bbox center/size/pixel aspect ratio, step & window displacement, FPS/stride-normalized speed (`units/s`), heading angle, relative area change rate, continuous visibility, and occlusion gap resets.
- **`behavior_classifier.py`** — Replaceable `VisualBehaviorClassifier` protocol with a transparent `HeuristicBehaviorClassifier` baseline (`classification_method="heuristic"`) and `OptionalModelBehaviorClassifier` adapter (`classification_method="model"`) for future fine-tuned posture/behaviour weights.
- **`behavior_tracker.py`** — Per-track `TemporalBehaviorTracker` applying majority-vote smoothing, timestamp-based `min_duration_seconds` hysteresis, occlusion-gap segment closure, contiguous transition boundaries, and cross-job resets.
- **`behavior_timeline.py`** — Aggregates per-track `AnimalBehaviorTimeline` and video-level `VideoBehaviorAnalytics` (distinguishing `total_observed_animal_time_seconds` from wall-clock `video_duration_seconds`).

### Supported Behaviour Categories
`STANDING`, `LYING`, `WALKING`, `FEEDING`, `DRINKING`, `INACTIVE`, and `UNKNOWN`.

- In **heuristic baseline mode** (when `SMART_SHED_BEHAVIOR_MODEL_PATH` is unset), proximity to a feeding or water zone **never** confirms `FEEDING` or `DRINKING` by itself — overlap is logged in `supporting_features` and noted honestly.
- Low detection confidence, small boxes, or ambiguous geometry return `UNKNOWN` instead of forcing a prediction.
- Every prediction keeps `confidence` separate from `evidence_quality` (`insufficient`, `low`, `moderate`, `high`).

### Zone Configuration Example
```dotenv
SMART_SHED_FEEDING_ZONES='[{"zone_id":"feed-1","name":"Main Manger","zone_type":"feeding","x1":0.0,"y1":0.4,"x2":0.45,"y2":1.0}]'
SMART_SHED_WATER_ZONES='[{"zone_id":"water-1","name":"East Trough","zone_type":"water","x1":0.7,"y1":0.5,"x2":0.95,"y2":0.9}]'
```

### Example Behaviour Timeline (`GET /api/v1/smart-shed/jobs/{job_id}/animals/1/timeline`)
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

### Future Learned Classifier Training & Attribution
- **Reference dataset:** Nilmini Pusweli, *Dataset for "A Computer Vision - based system for dairy cow behaviour monitoring in a barn environment"*, Zenodo (`https://doi.org/10.5281/zenodo.20426189`), **CC BY 4.0**.
- That dataset provides `LYING` (`class 0`, 5,456 boxes) and `STANDING` (`class 1`, 3,266 boxes) labels only — it does **not** label `WALKING`, `FEEDING`, `DRINKING`, or `INACTIVE`.
- **Important dataset viewpoint note:** Visual and dHash inspection confirmed the 11 `BarnCam-*` sequences originate from **2 physical fixed camera angles** (`BarnCam-01-01..07` overhead stalls at `1113×355`; `BarnCam-01-08..11` side alley at `496×286`). The original Roboflow `train/` and `valid/` folders leak all 11 sequences across both splits, so our pipeline ignores them and re-splits strictly by recording sequence.

## Lightweight Cattle Posture Classifier (Task 6.2)

Task 6.2 trains a lightweight `YOLO11n-cls` posture classifier (`LYING` vs `STANDING`) on padded individual cattle crops while keeping the Task 6.1 conservative heuristic (`heuristic_multifeature_v2`) as an automatic fallback.

### Reproducible Pipeline (Windows CMD, from `backend\`)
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

### Sequence-Grouped Split (`backend/datasets/cattle_posture/splits.json`, gitignored)
- **Train (7 sequences, 434 images, 5,159 crops):** `BarnCam-01-01, 03, 04, 05, 07, 09, 10` (`3,285 LYING`, `1,874 STANDING`; balanced to `3,285 / 3,285` via hardlink oversampling in `ultralytics_balanced/train` only).
- **Val (2 sequences, 97 images, 1,117 crops — untouched):** `BarnCam-01-02, 08` (`702 LYING`, `415 STANDING`).
- **Held-out Test (2 sequences, 237 images, 2,444 crops — untouched):** `BarnCam-01-06, 11` (`1,468 LYING`, `976 STANDING`). `BarnCam-01-06` is the source of `barncam_real_cows.mp4`.
- **Leakage check:** `0` camera overlaps, `0` source image overlaps, `0` exact SHA-256 overlaps. `2` of `8,722` boxes were rejected (`1` `too_small_dimension`, `1` `degenerate_raw_bbox`).

### Configuration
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

### Held-Out Test Summary (`n=2,444` crops: `BarnCam-01-06`, `BarnCam-01-11`)
| Approach | Coverage | UNKNOWN % | Overall Acc | Selective Acc | Macro F1 | ST→LY | LY→ST |
|---|---:|---:|---:|---:|---:|---:|---:|
| Task 6.1 Heuristic v2 | 6.71% | 93.29% | 6.22% | 92.68% | 0.1168 | 0 | 12 |
| Task 6.2 `yolo11n-cls` (`thr=0.50`) | 100.0% | 0.0% | 97.87% | 97.87% | 0.9780 | 3 | 49 |
| Task 6.2 `yolo11n-cls` (`thr=0.50`, unclipped only) | 49.71% | 50.29% | 49.26% | 99.09% | 0.6705 | 0 | 11 |

### Known Limitations (Task 6.2)
- **Two fixed barn viewpoints only:** High accuracy reflects generalization across unseen recording sequences from two HAMK dairy barn cameras — **not** guaranteed accuracy on new barns, camera angles, lighting, or **Indian cattle/buffalo breeds**.
- **Posture only (`LYING` / `STANDING`):** `FEEDING` and `DRINKING` remain **unsupported and unavailable** in Task 6 welfare assessments (`0` detections ⇒ `status="unavailable"`).
- **Upstream detector misses:** Standard COCO `yolo11n.pt` misses several lying stall cows behind metal rails and occasionally emits oversized boxes covering multiple stalls.
- **Not real-time / CPU-only:** Tested on Intel Core i5-8250U CPU (no CUDA GPU), ~`2.8–3.0 FPS` end-to-end on the 40-frame clip.
- **Not a diagnostic tool:** Posture predictions are monitoring indicators only and never diagnose disease, stress, or cruelty.

## Task 7: Welfare Validation & Evidence Reliability Audit

Run the reproducible reliability audit (writes `backend/models/task7_reliability_audit_report.json`, gitignored):
```cmd
.venv\Scripts\python.exe scripts\audit_welfare_reliability.py
```

### Reliability Guarantees Verified & Hardened
- **Held-frame confidence & welfare evidence integrity:** When `TemporalBehaviorTracker` holds a prior label against a disagreeing raw prediction, `BehaviorObservation` sets `smoothed_held=True`, preserves `raw_confidence`/`raw_evidence_quality` separately, attributes segment-matching average confidence instead of the disagreeing frame's confidence, and caps `evidence_quality` at `low` (or `insufficient` for `UNKNOWN`). Inside `welfare_features.py`, **every** `smoothed_held=True` observation is treated strictly as `UNKNOWN` so held frames can never inflate known counts, `known_behavior_percent`, posture/inactivity durations, sustained bout lengths, `known_average_confidence`, `evidence.completeness_ratio`, or `ATTENTION_REQUIRED` eligibility (while keeping display smoothing intact in `behaviors.json`/`timelines.json`).
- **Default-config local smoke test (`BarnCam-01-06`, 40 frames, `thr=0.85`, `abstain_on_edge_clipped=true` — local smoke test only, not independent welfare validation):** `110` observations, `50.91%` smoothed `UNKNOWN` (`41.82%` raw `UNKNOWN`), `24` `smoothed_held`, `0` `LYING↔STANDING` transitions, `8/8 INSUFFICIENT_EVIDENCE`, `provisional_score=null`, `10.18s` (`3.93 FPS` standalone CPU — not real-time).
- **Per-observation alert confidence gate:** `welfare_assessment.py` now requires `alert_reliable_observation_count >= SMART_SHED_WELFARE_ALERT_MIN_RELIABLE_OBSERVATIONS` (default `3`, each meeting `alert_min_confidence`), closing the loophole where a single high-confidence observation could pull the mean above threshold over weaker frames.
- **Consistent heuristic-only alert guard:** Both prolonged `LYING` and sustained `INACTIVE` alerts now require non-heuristic (`model`-based) evidence before triggering `ATTENTION_REQUIRED`.
- **Softmax overconfidence finding:** Read-only confidence audit on the held-out test split (`n=2,444`) showed `52` errors with `p10=0.6617`, **`p50=0.8662`**, **`p90=0.9969`**, `max=1.0000` (vs `2,392` correct: `p10=0.9768`, `p50=0.9999`). A single confidence threshold alone cannot eliminate overconfident errors, so edge-clipping abstention, temporal smoothing, and multi-observation alert gates remain essential.
- **Scope boundary:** The Zenodo posture dataset provides `LYING`/`STANDING` labels only — it does **not** validate overall animal welfare, health, distress, feeding, drinking, unseen farms, or Indian cattle/buffalo breeds.

## Task 8: Feeding & Drinking Recognition Feasibility Status

**Status:** **Blocked before model training (DoD Path B).** `FEEDING` and `DRINKING` remain **unsupported and `unavailable`** in Task 6 welfare assessments (`0` confirmed observations ⇒ `status="unavailable"`). Proximity to a feeding or water zone never confirms either behaviour.

### Supported vs Unsupported Behaviours
- **Model-supported (2-viewpoint dataset only):** `LYING`, `STANDING` (`backend/models/cattle_posture_best.pt`, CC BY 4.0 Zenodo `10.5281/zenodo.20426189`).
- **Heuristic activity descriptors (unvalidated):** `WALKING` (displacement speed), `INACTIVE` (sustained low motion; blocked from triggering heuristic-only `ATTENTION_REQUIRED`).
- **Abstention:** `UNKNOWN` (low confidence, edge clipping, tiny/occluded crops, missing head/muzzle evidence).
- **Unsupported / unavailable:** `FEEDING`, `DRINKING` (no verified head/muzzle-interaction dataset with proximity-without-interaction hard negatives and leak-free grouping on Indian dairy sheds).

### Candidate Dataset Audit Summary
- **`CattleBehaviours6`** (`10.5281/zenodo.23064957`, **CC BY 4.0**, 332.83 MB, *AgriEngineering* 2026) — inspected locally (gitignored). Contains 1,905 real 5 FPS cow-cropped clips (`feeding`: 399, `drinking`: 243, `standing-ruminating`: 446, `standing-self-grooming`: 352, `lying-ruminating`: 294, `lying-self-grooming`: 175). **Not used for training** because: (1) background shortcut risk (every inspected `feeding`/`drinking` clip shows the feed rail or trough with no `standing-near-feed/water-not-interacting` hard negatives), (2) anonymous clip filenames (`00001.mp4`...) omit camera/cow/session IDs so leak-free grouped splitting cannot be verified, (3) visual spot-check found posture label noise in grooming folders, (4) single UK Holstein-Friesian farm only, no head/muzzle keypoints.
- **`MmCows`** (`neis-lab/mmcows`, **CC BY-NC 4.0** data / MIT code, 20 GB `visual_data.zip`, 13 GB `cropped_bboxes.zip`) — strongest future research benchmark (`Feeding head up` vs `Feeding head down`, `Drinking`, cow IDs, multi-view bboxes), **blocked for now** by size and non-commercial `CC BY-NC 4.0` license.
- **`CVB`** (`arXiv:2305.16555`, 502 grazing clips) — pasture domain (not indoor shed CCTV) and no verified license file on GitHub.
- **`Japanese Black Beef Cow`** (Zenodo, **CC BY-NC-ND 4.0**) — non-commercial, no derivatives; primarily neck-accelerometer sensor data (6 cows).
- **Local `CowAnalysis_Dataset.zip`** (`10.5281/zenodo.20426189`, **CC BY 4.0**) — `LYING`/`STANDING` only (0 feeding/drinking labels).

### Future Requirement to Enable `FEEDING` / `DRINKING`
Collect shed CCTV clips across **multiple Indian dairy barns, cameras, and cattle/buffalo breeds** with: (1) camera, cow, and recording-session IDs for leak-free grouped splits, (2) explicit **hard negatives** (`standing-at-feed-bunk-not-feeding`, `standing-at-water-trough-not-drinking`), (3) head/muzzle visibility and interaction annotations (plus feed-bunk/trough polygons), and (4) minimum temporal bout evaluation with `UNKNOWN` abstention when heads are occluded.

## Evidence-Based Welfare Assessment Engine (Task 6)

> **Critical design principle:** VeriHerd never confuses **absence of evidence** with **evidence of poor welfare**. Animals with short, low-confidence, or mostly unknown observations always receive `INSUFFICIENT_EVIDENCE` with `provisional_score: null` — never an artificially low score. This is a monitoring and decision-support service, **not** a veterinary diagnostic tool.

### Architecture (`backend/app/services/smart_shed/`)
Completely independent of OpenCV/YOLO video processing:
- **`welfare_features.py`** — Deterministic sorting, deduplication of overlapping/duplicate timestamps, invalid-timestamp skipping, and gap-aware bout aggregation (`> max_gap_seconds` closes bouts so missing time is never counted as inactivity).
- **`welfare_confidence.py`** — Evaluates duration, observation count, known-behaviour coverage, confidence, and method provenance (`heuristic`-only is capped at `moderate`). Enforces a stricter gate (`is_sufficient_for_alert`) before any alert can fire.
- **`welfare_assessment.py`** — Evaluates 6 indicators (`resting_pattern`, `movement_pattern`, `feeding_activity`, `drinking_activity`, `inactivity`, `observation_reliability`) and assigns `INSUFFICIENT_EVIDENCE`, `OBSERVATIONS_AVAILABLE`, or `ATTENTION_REQUIRED`. Numerical scoring is **disabled by default** (`SMART_SHED_WELFARE_SCORING_ENABLED=false`) because Task 5 behaviour classifications are not yet ground-truth validated across all categories.
- **`welfare_explanations.py`** — Produces factual, non-diagnostic explanations and recommended observation/human-review actions grounded strictly in recorded observations.

### Optional Scoring Formula (Disabled by Default)
When explicitly enabled (`enable_scoring=true`) and `status != "INSUFFICIENT_EVIDENCE"`, weights from `SMART_SHED_WELFARE_SCORE_WEIGHTS` are **re-normalized across available indicators only** (`within_observed_norm=80`, `monitor=65`, `attention_required=40`). Unavailable indicators and `UNKNOWN` observations are never penalized.

### Example Response (`GET /api/v1/smart-shed/animals/1/welfare?job_id=<JOB_ID>`)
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

## Current Limitations (Prototype Stage)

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
- **Authentication:** Phase 1 Supabase JWT/RBAC auth is not yet wired; keep Smart Shed endpoints restricted to local/development environments.

## Running Tests

```powershell
python -m pytest -v
```
