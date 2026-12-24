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
- That dataset provides `lying` (`class 0`) and `standing` (`class 1`) boxes only — it does **not** label `WALKING`, `FEEDING`, `DRINKING`, or `INACTIVE`.
- To plug in a trained Ultralytics image classifier later, export cropped training images into `STANDING/`, `LYING/`, `FEEDING/`, `DRINKING/` folders, train a lightweight classifier (e.g., `yolo11n-cls.pt`), and set `SMART_SHED_BEHAVIOR_MODEL_PATH="models/cow_behavior_cls.pt"`.

## Current Limitations (Prototype Stage)

- **COCO class limitation:** Standard pretrained YOLO weights detect class `19` (`cow`) only. They do **not** contain a dedicated buffalo class or Indian cattle breed classes. Buffaloes must not be assumed accurately detected until a custom cattle+buffalo model is trained.
- **Temporary tracking IDs:** ByteTrack IDs (`Cow #1`, `Cow #2`) are video-specific estimates, not permanent animal identities. `unique_tracking_ids` may exceed the true animal count due to occlusion or ID switches, and `total_detections` counts bounding boxes across frames.
- **No clinical/welfare outputs:** This pipeline outputs detection and tracking only — no breed ID, behaviour recognition, disease diagnosis, or welfare scoring.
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
