"""Task 7 reproducible validation & evidence-reliability audit script.

Loads existing sequence-grouped dataset splits and evaluation artifacts, runs an
independent confidence-distribution & per-camera audit (without tuning on test),
optionally summarizes real BarnCam-01-06 pipeline outputs, and saves a structured
JSON report under the gitignored `backend/models/` directory.

IMPORTANT HONESTY BOUNDARY:
- The Zenodo posture dataset provides `LYING` and `STANDING` labels ONLY across
  two physical fixed barn camera viewpoints.
- This script does NOT validate overall animal welfare, health, comfort, stress,
  disease, or generalization to unseen farms or Indian cattle/buffalo breeds.

Usage (Windows CMD, from `backend/`):
    .venv\\Scripts\\python.exe scripts\\audit_welfare_reliability.py
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.schemas.smart_shed import BehaviorObservation
from app.services.smart_shed.welfare_assessment import (
    assess_job_welfare,
    build_welfare_config_from_settings,
)


def _percentiles(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"count": 0, "min": None, "p10": None, "p50": None, "p90": None, "max": None}
    arr = np.asarray(values, dtype=np.float64)
    return {
        "count": len(values),
        "min": round(float(arr.min()), 4),
        "p10": round(float(np.percentile(arr, 10)), 4),
        "p50": round(float(np.percentile(arr, 50)), 4),
        "p90": round(float(np.percentile(arr, 90)), 4),
        "max": round(float(arr.max()), 4),
    }


def _verify_eval_math(report: dict[str, Any]) -> dict[str, Any]:
    """Independently re-check confusion matrix totals and metric formulas."""
    checks: dict[str, bool] = {}
    for mode in ("heuristic_v2", "model_raw", "model_calibrated", "model_calibrated_unclipped"):
        m = report["held_out_test_results"][mode]
        cm = m["confusion_matrix"]
        tot = sum(cm[g][p] for g in ("LYING", "STANDING") for p in ("LYING", "STANDING", "UNKNOWN"))
        unk = cm["LYING"]["UNKNOWN"] + cm["STANDING"]["UNKNOWN"]
        pred = tot - unk
        corr = cm["LYING"]["LYING"] + cm["STANDING"]["STANDING"]
        ok = (
            tot == m["total"]
            and unk == m["unknown_count"]
            and pred == m["predicted"]
            and abs((pred / tot) - m["coverage"]) < 1e-3
            and abs((unk / tot) - m["unknown_rate"]) < 1e-3
            and abs((corr / tot) - m["overall_accuracy_all"]) < 1e-3
            and (pred == 0 or abs((corr / pred) - m["selective_accuracy_predicted"]) < 1e-3)
            and cm["STANDING"]["LYING"] == m["false_standing_as_lying"]
            and cm["LYING"]["STANDING"] == m["false_lying_as_standing"]
        )
        checks[mode] = ok
    return checks


def _run_confidence_audit(
    *,
    dataset_root: Path,
    model_path: Path,
    imgsz: int,
    device: str,
    batch_size: int = 64,
) -> dict[str, Any]:
    """Compute per-camera confidence distributions for correct vs incorrect test predictions."""
    from ultralytics import YOLO

    manifest = dataset_root / "manifest.csv"
    with manifest.open("r", encoding="utf-8") as fh:
        test_rows = [r for r in csv.DictReader(fh) if r["split"] == "test"]

    model = YOLO(str(model_path))
    correct_confs: list[float] = []
    error_confs: list[float] = []
    per_cam: dict[str, dict[str, Any]] = {}
    cam_correct: dict[str, list[float]] = {}
    cam_error: dict[str, list[float]] = {}
    cam_counts: dict[str, Counter[str]] = {}

    for start in range(0, len(test_rows), batch_size):
        chunk = test_rows[start : start + batch_size]
        paths = [str(dataset_root / r["crop_filename"]) for r in chunk]
        results = model.predict(source=paths, imgsz=imgsz, device=device, verbose=False)
        for row, res in zip(chunk, results):
            cam = row["camera_id"]
            gt = row["class_name"]
            top_idx = int(res.probs.top1)
            top_conf = float(res.probs.top1conf)
            pred = str(res.names.get(top_idx, "UNKNOWN")).strip().upper()
            cam_correct.setdefault(cam, [])
            cam_error.setdefault(cam, [])
            cam_counts.setdefault(cam, Counter())
            cam_counts[cam][f"{gt}->{pred}"] += 1
            if pred == gt:
                correct_confs.append(top_conf)
                cam_correct[cam].append(top_conf)
            else:
                error_confs.append(top_conf)
                cam_error[cam].append(top_conf)

    for cam in sorted(cam_counts):
        c = cam_counts[cam]
        per_cam[cam] = {
            "total": sum(c.values()),
            "confusion": dict(sorted(c.items())),
            "correct_confidence": _percentiles(cam_correct[cam]),
            "incorrect_confidence": _percentiles(cam_error[cam]),
            "false_standing_as_lying": c["STANDING->LYING"],
            "false_lying_as_standing": c["LYING->STANDING"],
        }

    return {
        "evaluated_split": "test (read-only audit — no threshold tuning)",
        "total_crops": len(test_rows),
        "class_names": dict(model.names),
        "overall_correct_confidence": _percentiles(correct_confs),
        "overall_incorrect_confidence": _percentiles(error_confs),
        "per_camera": per_cam,
    }


def _summarize_real_video_runs(verification_dir: Path, settings: Settings) -> dict[str, Any]:
    """Summarize welfare evidence availability across any local Task 6.2 BarnCam runs."""
    cfg = build_welfare_config_from_settings(settings)
    runs: dict[str, Any] = {}
    if not verification_dir.is_dir():
        return runs

    for run_dir in sorted(verification_dir.glob("run_t62*")):
        beh_files = list((run_dir / "outputs").glob("*/behaviors.json"))
        if not beh_files:
            continue
        beh_data = json.loads(beh_files[0].read_text(encoding="utf-8"))
        obs = [BehaviorObservation.model_validate(o) for o in beh_data["observations"]]
        welfare = assess_job_welfare(
            obs,
            job_id=beh_data["job_id"],
            video_id=beh_data["video_id"],
            config=cfg,
        )
        unknown_cnt = sum(1 for o in obs if o.behavior == "UNKNOWN")
        held_cnt = sum(1 for o in obs if o.smoothed_held)
        runs[run_dir.name] = {
            "source_type": "real_video_smoke_test (BarnCam-01-06, 40 frames)",
            "total_observations": len(obs),
            "unknown_observations": unknown_cnt,
            "unknown_percent": round((unknown_cnt / len(obs)) * 100.0, 2) if obs else 0.0,
            "smoothed_held_observations": held_cnt,
            "unique_tracks": welfare.total_tracks_assessed,
            "welfare_status_counts": dict(welfare.status_counts),
            "any_provisional_score": any(a.provisional_score is not None for a in welfare.assessments),
            "feeding_available_tracks": sum(
                1
                for a in welfare.assessments
                for ind in a.indicators
                if ind.indicator == "feeding_activity" and ind.available
            ),
            "drinking_available_tracks": sum(
                1
                for a in welfare.assessments
                for ind in a.indicators
                if ind.indicator == "drinking_activity" and ind.available
            ),
            "observation_confs": _percentiles([o.confidence for o in obs]),
        }
    return runs


def main() -> None:
    parser = argparse.ArgumentParser(description="Task 7 welfare & posture reliability audit.")
    parser.add_argument("--dataset-root", type=Path, default=BACKEND_DIR / "datasets/cattle_posture")
    parser.add_argument("--model-path", type=Path, default=BACKEND_DIR / "models/cattle_posture_best.pt")
    parser.add_argument("--eval-report", type=Path, default=BACKEND_DIR / "models/cattle_posture_eval_report.json")
    parser.add_argument("--verification-dir", type=Path, default=BACKEND_DIR / "data/smart_shed/verification")
    parser.add_argument("--output-path", type=Path, default=BACKEND_DIR / "models/task7_reliability_audit_report.json")
    parser.add_argument("--skip-model-inference", action="store_true")
    args = parser.parse_args()

    settings = Settings()
    eval_report = json.loads(args.eval_report.read_text(encoding="utf-8"))
    splits = json.loads((args.dataset_root / "splits.json").read_text(encoding="utf-8"))

    audit: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope_and_honesty_notice": (
            "Dataset evaluation covers LYING and STANDING posture labels across 11 sequences "
            "from ONLY TWO physical fixed barn camera viewpoints (Zenodo 10.5281/zenodo.20426189, "
            "CC BY 4.0). It does NOT validate overall animal welfare, health, comfort, distress, "
            "feeding, drinking, Indian cattle/buffalo breeds, or unseen farms."
        ),
        "config_snapshot": {
            "SMART_SHED_BEHAVIOR_MODEL_CONFIDENCE_THRESHOLD": settings.SMART_SHED_BEHAVIOR_MODEL_CONFIDENCE_THRESHOLD,
            "SMART_SHED_BEHAVIOR_MODEL_IMGSZ": settings.SMART_SHED_BEHAVIOR_MODEL_IMGSZ,
            "SMART_SHED_BEHAVIOR_ABSTAIN_EDGE_CLIPPED": settings.SMART_SHED_BEHAVIOR_ABSTAIN_EDGE_CLIPPED,
            "SMART_SHED_BEHAVIOR_CROP_PADDING": settings.SMART_SHED_BEHAVIOR_CROP_PADDING,
            "SMART_SHED_BEHAVIOR_MAX_GAP_SECONDS": settings.SMART_SHED_BEHAVIOR_MAX_GAP_SECONDS,
            "SMART_SHED_WELFARE_MIN_DURATION_SECONDS": settings.SMART_SHED_WELFARE_MIN_DURATION_SECONDS,
            "SMART_SHED_WELFARE_MIN_KNOWN_PERCENT": settings.SMART_SHED_WELFARE_MIN_KNOWN_PERCENT,
            "SMART_SHED_WELFARE_MIN_CONFIDENCE": settings.SMART_SHED_WELFARE_MIN_CONFIDENCE,
            "SMART_SHED_WELFARE_MIN_OBSERVATIONS": settings.SMART_SHED_WELFARE_MIN_OBSERVATIONS,
            "SMART_SHED_WELFARE_MAX_GAP_SECONDS": settings.SMART_SHED_WELFARE_MAX_GAP_SECONDS,
            "SMART_SHED_WELFARE_ALERT_MIN_CONFIDENCE": settings.SMART_SHED_WELFARE_ALERT_MIN_CONFIDENCE,
            "SMART_SHED_WELFARE_ALERT_MIN_RELIABLE_OBSERVATIONS": settings.SMART_SHED_WELFARE_ALERT_MIN_RELIABLE_OBSERVATIONS,
            "SMART_SHED_WELFARE_SCORING_ENABLED": settings.SMART_SHED_WELFARE_SCORING_ENABLED,
        },
        "dataset_splits_summary": {
            "split_image_counts": splits["split_image_counts"],
            "split_crop_counts": splits["split_crop_counts"],
            "leakage_verification": splits["leakage_verification"],
        },
        "eval_math_verification": _verify_eval_math(eval_report),
        "held_out_test_summary": {
            mode: {
                k: eval_report["held_out_test_results"][mode][k]
                for k in (
                    "total",
                    "coverage",
                    "unknown_rate",
                    "overall_accuracy_all",
                    "selective_accuracy_predicted",
                    "macro_f1_over_all",
                    "false_standing_as_lying",
                    "false_lying_as_standing",
                )
            }
            for mode in ("heuristic_v2", "model_raw", "model_calibrated", "model_calibrated_unclipped")
        },
        "real_video_smoke_tests": _summarize_real_video_runs(args.verification_dir, settings),
    }

    if not args.skip_model_inference and args.model_path.is_file():
        audit["confidence_distribution_test_readonly"] = _run_confidence_audit(
            dataset_root=args.dataset_root,
            model_path=args.model_path,
            imgsz=settings.SMART_SHED_BEHAVIOR_MODEL_IMGSZ,
            device="cpu",
        )

    args.output_path.parent.mkdir(parents=True, exist_ok=True)
    args.output_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
