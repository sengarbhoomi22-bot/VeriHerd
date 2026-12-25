"""End-to-end validation of Task 6.2 posture classifier on real BarnCam-01-06 clip.

Matches the exact 40-frame clip (`barncam_real_cows.mp4`, frames 0..39 of
held-out test sequence `BarnCam-01-06`) against ground-truth YOLO annotations
from `CowAnalysis_Dataset.zip`.

Also benchmarks:
- Total processing time and effective FPS
- Process RSS memory usage
- Task 6 welfare assessment statuses (ensuring safeguards remain intact)
- Keyframe exports for visual inspection (`t62_frame_00.jpg`, `t62_frame_19.jpg`, `t62_frame_39.jpg`)

Usage (Windows CMD, from `backend/`):
    .venv\\Scripts\\python.exe scripts\\validate_posture_barncam.py
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import sys
import time
import zipfile

import cv2

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.services.smart_shed.detector import UltralyticsYoloByteTrackEngine
from app.services.smart_shed.pipeline import run_video_processing_pipeline
from app.services.smart_shed.storage import LocalVideoStorage
from app.services.smart_shed.video_io import inspect_video
from app.services.smart_shed.welfare_assessment import (
    assess_job_welfare,
    build_welfare_config_from_settings,
)
from app.schemas.smart_shed import BehaviorObservation, SmartShedVideoMetadata


def _iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    denom = area_a + area_b - inter
    return inter / denom if denom > 0 else 0.0


def _load_barncam06_gt(zip_path: Path, frame_w: int, frame_h: int) -> dict[int, list[tuple[str, tuple[float, float, float, float]]]]:
    gt: dict[int, list[tuple[str, tuple[float, float, float, float]]]] = {}
    pat = re.compile(r"BarnCam-01-06_frame_(\d+)_jpg")
    cls_map = {0: "LYING", 1: "STANDING"}
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            if "/labels/" not in name or not name.endswith(".txt"):
                continue
            m = pat.search(name)
            if not m:
                continue
            fidx = int(m.group(1))
            if fidx >= 40:
                continue
            boxes: list[tuple[str, tuple[float, float, float, float]]] = []
            for line in zf.read(name).decode("utf-8", errors="ignore").splitlines():
                parts = line.strip().split()
                if len(parts) < 5:
                    continue
                cls_id = int(parts[0])
                xc, yc, bw, bh = map(float, parts[1:5])
                x1 = (xc - bw / 2.0) * frame_w
                y1 = (yc - bh / 2.0) * frame_h
                x2 = (xc + bw / 2.0) * frame_w
                y2 = (yc + bh / 2.0) * frame_h
                boxes.append((cls_map.get(cls_id, "UNKNOWN"), (x1, y1, x2, y2)))
            gt[fidx] = boxes
    return gt


def _get_rss_mb() -> float | None:
    try:
        import ctypes
        from ctypes import wintypes

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)
        hproc = ctypes.windll.kernel32.GetCurrentProcess()
        if ctypes.windll.psapi.GetProcessMemoryInfo(hproc, ctypes.byref(counters), counters.cb):
            return round(counters.PeakWorkingSetSize / (1024 * 1024), 1)
    except Exception:
        return None
    return None


def validate_on_barncam(
    *,
    video_path: Path,
    zip_path: Path,
    model_path: Path,
    model_confidence_threshold: float,
    abstain_on_edge_clipped: bool,
    imgsz: int = 160,
    tag: str = "t62",
    save_keyframes: bool = True,
) -> dict:
    work_dir = BACKEND_DIR / "data" / "smart_shed" / "verification" / f"run_{tag}"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    storage = LocalVideoStorage(work_dir)
    storage.ensure_directories()
    from datetime import datetime, timezone
    from app.services.smart_shed.storage import generate_video_id

    vid = generate_video_id()
    dst_video = storage.uploads_dir / f"{vid}.mp4"
    shutil.copy2(video_path, dst_video)

    insp = inspect_video(dst_video)
    meta = SmartShedVideoMetadata(
        video_id=vid,
        original_filename="barncam_real_cows.mp4",
        stored_filename=f"{vid}.mp4",
        file_size_bytes=dst_video.stat().st_size,
        duration_seconds=insp.duration_seconds,
        fps=insp.fps,
        total_frame_count=insp.total_frame_count,
        width=insp.width,
        height=insp.height,
        uploaded_at=datetime.now(timezone.utc),
    )
    gt_by_frame = _load_barncam06_gt(zip_path, meta.width, meta.height)

    settings = Settings(
        SMART_SHED_STORAGE_DIR=str(work_dir),
        SMART_SHED_MODEL_WEIGHTS=str(BACKEND_DIR / "yolo11n.pt"),
        SMART_SHED_DEVICE="cpu",
        SMART_SHED_FRAME_STRIDE=1,
        SMART_SHED_BEHAVIOR_ENABLED=True,
        SMART_SHED_BEHAVIOR_OVERLAY_ENABLED=True,
        SMART_SHED_BEHAVIOR_MODEL_PATH=str(model_path),
        SMART_SHED_BEHAVIOR_MODEL_CONFIDENCE_THRESHOLD=model_confidence_threshold,
        SMART_SHED_BEHAVIOR_MODEL_IMGSZ=imgsz,
        SMART_SHED_BEHAVIOR_ABSTAIN_EDGE_CLIPPED=abstain_on_edge_clipped,
        SMART_SHED_BEHAVIOR_CROP_PADDING=0.10,
    )
    engine = UltralyticsYoloByteTrackEngine(
        weights_path=settings.SMART_SHED_MODEL_WEIGHTS,
        confidence_threshold=settings.SMART_SHED_CONFIDENCE_THRESHOLD,
        iou_threshold=settings.SMART_SHED_IOU_THRESHOLD,
        image_size=settings.SMART_SHED_IMAGE_SIZE,
        device=settings.SMART_SHED_DEVICE,
        target_classes=settings.SMART_SHED_TARGET_CLASSES,
        tracker_config=settings.SMART_SHED_TRACKER_CONFIG,
    )

    job_id = generate_video_id()
    t0 = time.perf_counter()
    summary, detections = run_video_processing_pipeline(
        job_id=job_id,
        metadata=meta,
        storage=storage,
        engine=engine,
        settings=settings,
    )
    wall_sec = round(time.perf_counter() - t0, 3)

    # Load behaviors written by pipeline.
    beh_path = storage.build_output_dir(job_id) / "behaviors.json"
    beh_data = json.loads(beh_path.read_text(encoding="utf-8"))
    obs_list = [BehaviorObservation.model_validate(o) for o in beh_data["observations"]]
    obs_by_key = {(o.frame_number, o.track_id): o for o in obs_list}

    cm: Counter[str] = Counter()
    raw_cm: Counter[str] = Counter()
    unmatched = 0
    for fr in detections.frames:
        gt_boxes = gt_by_frame.get(fr.frame_number, [])
        used_gt: set[int] = set()
        for det in fr.detections:
            if det.track_id is None:
                continue
            obs = obs_by_key.get((fr.frame_number, det.track_id))
            if obs is None:
                continue
            pred_box = (det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2)
            best_iou, best_idx = 0.0, -1
            for gi, (_, gbox) in enumerate(gt_boxes):
                if gi in used_gt:
                    continue
                ov = _iou(pred_box, gbox)
                if ov > best_iou:
                    best_iou, best_idx = ov, gi
            if best_idx >= 0 and best_iou >= 0.40:
                used_gt.add(best_idx)
                gt_lbl = gt_boxes[best_idx][0]
                cm[f"{gt_lbl}->{obs.behavior}"] += 1
                raw_cm[f"{gt_lbl}->{obs.raw_behavior}"] += 1
            else:
                unmatched += 1

    # Precision for STANDING & LYING (smoothed).
    st_tp = cm["STANDING->STANDING"]
    st_fp = cm["LYING->STANDING"]
    ly_tp = cm["LYING->LYING"]
    ly_fp = cm["STANDING->LYING"]
    st_prec = round(st_tp / (st_tp + st_fp), 4) if (st_tp + st_fp) > 0 else None
    ly_prec = round(ly_tp / (ly_tp + ly_fp), 4) if (ly_tp + ly_fp) > 0 else None

    # Welfare safeguard verification.
    welfare_cfg = build_welfare_config_from_settings(settings)
    welfare_resp = assess_job_welfare(
        job_id=job_id,
        video_id=meta.video_id,
        observations=obs_list,
        config=welfare_cfg,
    )
    welfare_statuses = Counter(a.status for a in welfare_resp.assessments)

    # Export keyframes for manual inspection.
    out_mp4 = work_dir / summary.output_video_path
    exported_frames: list[str] = []
    if save_keyframes and out_mp4.is_file():
        cap = cv2.VideoCapture(str(out_mp4))
        for idx in (0, 19, 39):
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if ok and frame is not None:
                dst = BACKEND_DIR / "data" / "smart_shed" / "verification" / f"{tag}_frame_{idx:02d}.jpg"
                cv2.imwrite(str(dst), frame)
                exported_frames.append(str(dst))
        cap.release()

    return {
        "tag": tag,
        "model_path": str(model_path),
        "model_confidence_threshold": model_confidence_threshold,
        "abstain_on_edge_clipped": abstain_on_edge_clipped,
        "frames_processed": summary.total_frames_processed,
        "total_detections": summary.total_detections,
        "unique_tracking_ids": summary.unique_tracking_ids,
        "behavior_observations": len(obs_list),
        "unknown_behavior_percentage": summary.unknown_behavior_percentage,
        "classification_methods": summary.behavior_classification_methods,
        "wall_seconds": wall_sec,
        "effective_fps": round(summary.total_frames_processed / max(wall_sec, 1e-6), 2),
        "peak_rss_mb": _get_rss_mb(),
        "smoothed_confusion": dict(sorted(cm.items())),
        "raw_confusion": dict(sorted(raw_cm.items())),
        "unmatched_low_iou": unmatched,
        "standing_precision_smoothed": st_prec,
        "lying_precision_smoothed": ly_prec,
        "welfare_statuses": dict(welfare_statuses),
        "welfare_any_score_non_null": any(a.provisional_score is not None for a in welfare_resp.assessments),
        "exported_keyframes": exported_frames,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Task 6.2 model on real BarnCam-01-06 clip.")
    parser.add_argument("--video", type=Path, default=BACKEND_DIR / "data/smart_shed/verification/barncam_real_cows.mp4")
    parser.add_argument("--zip-path", type=Path, default=BACKEND_DIR / "data/smart_shed/verification/CowAnalysis_Dataset.zip")
    parser.add_argument("--model", type=Path, default=BACKEND_DIR / "models/cattle_posture_best.pt")
    parser.add_argument("--threshold", type=float, default=0.75)
    parser.add_argument("--imgsz", type=int, default=160)
    parser.add_argument("--allow-edge-clipped", action="store_true")
    parser.add_argument("--tag", type=str, default="t62")
    args = parser.parse_args()

    res = validate_on_barncam(
        video_path=args.video,
        zip_path=args.zip_path,
        model_path=args.model,
        model_confidence_threshold=args.threshold,
        abstain_on_edge_clipped=not args.allow_edge_clipped,
        imgsz=args.imgsz,
        tag=args.tag,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
