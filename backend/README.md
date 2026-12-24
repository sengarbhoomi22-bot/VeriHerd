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
| `SMART_SHED_PIPELINE_VERSION` | `0.2.0` | Version tag included in job summaries. |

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
