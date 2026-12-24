"""Evaluate heuristic baseline, raw posture model, and calibrated-abstention model.

Strict anti-leakage protocol:
1. Confidence abstention threshold is swept ONLY on the camera-grouped `val` split.
2. The held-out `test` split (`BarnCam-01-06`, `BarnCam-01-11`) is evaluated ONCE
   using the threshold locked from `val`.
3. Reports full confusion matrices, per-class P/R/F1, macro F1, balanced accuracy,
   overall accuracy (both conditional on predicted and total), coverage, UNKNOWN rate,
   false `STANDING->LYING`, false `LYING->STANDING`, selective accuracy curve, and
   per-camera test breakdown.

Usage (Windows CMD, from `backend/`):
    .venv\\Scripts\\python.exe scripts\\evaluate_posture_classifier.py
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import sys
import time
from typing import Any

import cv2
import numpy as np

# Ensure `app` package is importable when invoked as `scripts/evaluate_posture_classifier.py`.
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.smart_shed import MotionFeatures
from app.services.smart_shed.behavior_classifier import HeuristicBehaviorClassifier

POSTURE_CLASSES = ("LYING", "STANDING")


def compute_metrics(
    y_true: list[str],
    y_pred: list[str],
) -> dict[str, Any]:
    """Compute honest posture classification metrics including coverage and abstention."""
    total = len(y_true)
    if total == 0:
        return {"total": 0}

    # Confusion counts over {LYING, STANDING} x {LYING, STANDING, UNKNOWN}
    cm: dict[str, dict[str, int]] = {
        gt: {"LYING": 0, "STANDING": 0, "UNKNOWN": 0} for gt in POSTURE_CLASSES
    }
    for gt, pr in zip(y_true, y_pred):
        pr_key = pr if pr in ("LYING", "STANDING") else "UNKNOWN"
        cm[gt][pr_key] += 1

    unknown_count = cm["LYING"]["UNKNOWN"] + cm["STANDING"]["UNKNOWN"]
    predicted_count = total - unknown_count
    coverage = predicted_count / total
    unknown_rate = unknown_count / total

    correct = cm["LYING"]["LYING"] + cm["STANDING"]["STANDING"]
    overall_acc_all = correct / total
    selective_acc = correct / predicted_count if predicted_count > 0 else None

    per_class: dict[str, dict[str, Any]] = {}
    f1s: list[float] = []
    recalls_known: list[float] = []
    recalls_all: list[float] = []
    for cls in POSTURE_CLASSES:
        tp = cm[cls][cls]
        fp = sum(cm[other][cls] for other in POSTURE_CLASSES if other != cls)
        fn_all = sum(cm[cls][p] for p in ("LYING", "STANDING", "UNKNOWN") if p != cls)
        fn_known = sum(cm[cls][p] for p in POSTURE_CLASSES if p != cls)
        support = tp + fn_all
        predicted_cls = tp + fp
        known_support = tp + fn_known

        prec = tp / predicted_cls if predicted_cls > 0 else None
        rec_all = tp / support if support > 0 else None
        rec_known = tp / known_support if known_support > 0 else None
        f1_all = (
            (2 * prec * rec_all) / (prec + rec_all)
            if prec is not None and rec_all is not None and (prec + rec_all) > 0
            else None
        )
        f1_known = (
            (2 * prec * rec_known) / (prec + rec_known)
            if prec is not None and rec_known is not None and (prec + rec_known) > 0
            else None
        )
        per_class[cls] = {
            "support": support,
            "predicted_as_class": predicted_cls,
            "abstained": cm[cls]["UNKNOWN"],
            "precision": round(prec, 4) if prec is not None else None,
            "recall_over_all": round(rec_all, 4) if rec_all is not None else None,
            "recall_over_predicted": round(rec_known, 4) if rec_known is not None else None,
            "f1_over_all": round(f1_all, 4) if f1_all is not None else None,
            "f1_over_predicted": round(f1_known, 4) if f1_known is not None else None,
        }
        if f1_all is not None:
            f1s.append(f1_all)
        if rec_known is not None:
            recalls_known.append(rec_known)
        if rec_all is not None:
            recalls_all.append(rec_all)

    macro_f1 = round(sum(f1s) / len(f1s), 4) if len(f1s) == 2 else None
    balanced_acc_predicted = (
        round(sum(recalls_known) / len(recalls_known), 4)
        if len(recalls_known) == 2
        else None
    )
    balanced_acc_all = (
        round(sum(recalls_all) / len(recalls_all), 4) if len(recalls_all) == 2 else None
    )

    return {
        "total": total,
        "predicted": predicted_count,
        "unknown_count": unknown_count,
        "coverage": round(coverage, 4),
        "unknown_rate": round(unknown_rate, 4),
        "overall_accuracy_all": round(overall_acc_all, 4),
        "selective_accuracy_predicted": (
            round(selective_acc, 4) if selective_acc is not None else None
        ),
        "balanced_accuracy_predicted": balanced_acc_predicted,
        "balanced_accuracy_all": balanced_acc_all,
        "macro_f1_over_all": macro_f1,
        "false_standing_as_lying": cm["STANDING"]["LYING"],
        "false_lying_as_standing": cm["LYING"]["STANDING"],
        "confusion_matrix": cm,
        "per_class": per_class,
    }


def _row_to_static_features(row: dict[str, str], idx: int) -> MotionFeatures:
    """Construct static single-frame `MotionFeatures` from a manifest row."""
    img_w = float(row["img_w"])
    img_h = float(row["img_h"])
    x1 = float(row["raw_x1"])
    y1 = float(row["raw_y1"])
    x2 = float(row["raw_x2"])
    y2 = float(row["raw_y2"])
    wn = max((x2 - x1) / img_w, 1e-6)
    hn = max((y2 - y1) / img_h, 1e-6)
    cx = (x1 + x2) / (2.0 * img_w)
    cy = (y1 + y2) / (2.0 * img_h)
    edge_clipped = str(row["edge_clipped"]).lower() == "true"
    return MotionFeatures(
        track_id=idx,
        frame_number=0,
        timestamp_seconds=0.0,
        observation_count=1,
        center_x_norm=cx,
        center_y_norm=cy,
        width_norm=wn,
        height_norm=hn,
        aspect_ratio=float(row["raw_aspect_ratio"]),
        area_norm=float(row["area_norm"]),
        step_displacement_norm=0.0,
        speed_norm_per_sec=None,
        window_displacement_norm=0.0,
        window_speed_norm_per_sec=None,
        direction_degrees=None,
        relative_area_change_rate=None,
        bottom_y_norm=min(1.0, max(0.0, y2 / img_h)),
        edge_clipped=edge_clipped,
        aspect_ratio_change_rate=None,
        continuous_visibility_seconds=0.0,
        time_since_prev_obs_seconds=None,
    )


def _predict_model_batch(
    model: Any,
    dataset_root: Path,
    rows: list[dict[str, str]],
    *,
    device: str = "cpu",
    imgsz: int = 160,
    batch_size: int = 64,
) -> tuple[list[tuple[str, float]], float]:
    """Run CPU batch prediction across manifest rows; return (label, conf) + elapsed sec."""
    preds: list[tuple[str, float]] = []
    t0 = time.perf_counter()
    for start in range(0, len(rows), batch_size):
        chunk = rows[start : start + batch_size]
        paths = [str(dataset_root / r["crop_filename"]) for r in chunk]
        results = model.predict(
            source=paths,
            imgsz=imgsz,
            device=device,
            verbose=False,
        )
        for res in results:
            probs = res.probs
            top_idx = int(probs.top1)
            top_conf = float(probs.top1conf)
            label = str(res.names.get(top_idx, "UNKNOWN")).strip().upper()
            preds.append((label, top_conf))
    return preds, time.perf_counter() - t0


def evaluate_all(
    *,
    dataset_root: Path,
    model_path: Path,
    output_path: Path = Path("models/cattle_posture_eval_report.json"),
    device: str = "cpu",
    imgsz: int = 160,
) -> dict[str, Any]:
    """Run validation calibration and final held-out test evaluation."""
    from ultralytics import YOLO

    manifest_path = dataset_root / "manifest.csv"
    with manifest_path.open("r", encoding="utf-8") as fh:
        all_rows = list(csv.DictReader(fh))

    val_rows = [r for r in all_rows if r["split"] == "val"]
    test_rows = [r for r in all_rows if r["split"] == "test"]
    if not val_rows or not test_rows:
        raise ValueError("Manifest must contain non-empty 'val' and 'test' splits.")

    # Verify zero camera overlap between val and test before doing anything.
    val_cams = sorted({r["camera_id"] for r in val_rows})
    test_cams = sorted({r["camera_id"] for r in test_rows})
    if set(val_cams) & set(test_cams):
        raise AssertionError(f"Camera leakage between val and test: {set(val_cams) & set(test_cams)}")

    # 1. Load model once and measure init time.
    t_init0 = time.perf_counter()
    model = YOLO(str(model_path))
    init_sec = time.perf_counter() - t_init0

    # Measure single-crop cold + warm latency.
    sample_img = cv2.imread(str(dataset_root / val_rows[0]["crop_filename"]))
    t_s0 = time.perf_counter()
    _ = model.predict(source=sample_img, imgsz=imgsz, device=device, verbose=False)
    first_crop_ms = (time.perf_counter() - t_s0) * 1000.0
    latencies: list[float] = []
    for r in val_rows[:50]:
        im = cv2.imread(str(dataset_root / r["crop_filename"]))
        t_c0 = time.perf_counter()
        _ = model.predict(source=im, imgsz=imgsz, device=device, verbose=False)
        latencies.append((time.perf_counter() - t_c0) * 1000.0)
    avg_single_crop_ms = float(np.mean(latencies))

    # 2. Predict on VAL and calibrate abstention threshold ONLY on VAL.
    val_true = [r["class_name"] for r in val_rows]
    val_raw_preds, val_elapsed = _predict_model_batch(
        model, dataset_root, val_rows, device=device, imgsz=imgsz
    )
    thresholds = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95]
    val_sweep: list[dict[str, Any]] = []
    for thr in thresholds:
        preds_thr = [lbl if conf >= thr else "UNKNOWN" for lbl, conf in val_raw_preds]
        m = compute_metrics(val_true, preds_thr)
        val_sweep.append(
            {
                "threshold": thr,
                "coverage": m["coverage"],
                "unknown_rate": m["unknown_rate"],
                "selective_accuracy": m["selective_accuracy_predicted"],
                "balanced_accuracy_predicted": m["balanced_accuracy_predicted"],
                "macro_f1_over_all": m["macro_f1_over_all"],
                "false_standing_as_lying": m["false_standing_as_lying"],
                "false_lying_as_standing": m["false_lying_as_standing"],
            }
        )

    # Select calibrated threshold strictly on VAL:
    # Target the highest threshold achieving selective_accuracy >= 0.90 while keeping
    # coverage >= 0.55; fallback to highest macro_f1_over_all if none reaches 0.90.
    candidates = [
        row
        for row in val_sweep
        if (row["selective_accuracy"] or 0.0) >= 0.90 and row["coverage"] >= 0.55
    ]
    if candidates:
        # Pick the candidate with the highest macro_f1_over_all (breaks ties by coverage).
        best_val = max(
            candidates,
            key=lambda x: (x["macro_f1_over_all"] or 0.0, x["coverage"]),
        )
        selection_rule = "val: max macro_f1_over_all with selective_accuracy>=0.90 and coverage>=0.55"
    else:
        best_val = max(val_sweep, key=lambda x: (x["macro_f1_over_all"] or 0.0))
        selection_rule = "val: fallback max macro_f1_over_all"
    calibrated_threshold = float(best_val["threshold"])

    # 3. Also evaluate Task 6.1 heuristic baseline on VAL and TEST.
    heuristic = HeuristicBehaviorClassifier()
    val_heur = [
        heuristic.classify(None, _row_to_static_features(r, i), detection_confidence=0.85).behavior
        for i, r in enumerate(val_rows)
    ]
    test_true = [r["class_name"] for r in test_rows]
    test_heur = [
        heuristic.classify(None, _row_to_static_features(r, i), detection_confidence=0.85).behavior
        for i, r in enumerate(test_rows)
    ]

    # 4. Run ONCE on held-out TEST split (never tuned on test!).
    test_raw_preds, test_elapsed = _predict_model_batch(
        model, dataset_root, test_rows, device=device, imgsz=imgsz
    )
    test_raw_labels = [lbl for lbl, _ in test_raw_preds]
    test_cal_labels = [
        lbl if conf >= calibrated_threshold else "UNKNOWN" for lbl, conf in test_raw_preds
    ]
    test_cal_unclipped_labels = [
        lbl
        if (conf >= calibrated_threshold and str(r["edge_clipped"]).lower() != "true")
        else "UNKNOWN"
        for r, (lbl, conf) in zip(test_rows, test_raw_preds)
    ]

    # Per-camera test breakdown.
    per_camera: dict[str, dict[str, Any]] = {}
    for cam in test_cams:
        idxs = [i for i, r in enumerate(test_rows) if r["camera_id"] == cam]
        c_true = [test_true[i] for i in idxs]
        per_camera[cam] = {
            "heuristic_v2": compute_metrics(c_true, [test_heur[i] for i in idxs]),
            "model_raw": compute_metrics(c_true, [test_raw_labels[i] for i in idxs]),
            "model_calibrated": compute_metrics(c_true, [test_cal_labels[i] for i in idxs]),
            "model_calibrated_unclipped": compute_metrics(
                c_true, [test_cal_unclipped_labels[i] for i in idxs]
            ),
        }

    # Test selective curve for transparency (NOT used for selecting threshold!).
    test_selective_curve: list[dict[str, Any]] = []
    for thr in thresholds:
        preds_thr = [lbl if conf >= thr else "UNKNOWN" for lbl, conf in test_raw_preds]
        m = compute_metrics(test_true, preds_thr)
        test_selective_curve.append(
            {
                "threshold": thr,
                "coverage": m["coverage"],
                "unknown_rate": m["unknown_rate"],
                "selective_accuracy": m["selective_accuracy_predicted"],
                "false_standing_as_lying": m["false_standing_as_lying"],
                "false_lying_as_standing": m["false_lying_as_standing"],
            }
        )

    report = {
        "model_path": str(model_path),
        "imgsz": imgsz,
        "device": device,
        "val_cameras": val_cams,
        "test_cameras": test_cams,
        "latency_benchmarks": {
            "model_init_seconds": round(init_sec, 4),
            "first_single_crop_ms": round(first_crop_ms, 2),
            "avg_single_crop_ms_50": round(avg_single_crop_ms, 2),
            "val_batch_total_seconds": round(val_elapsed, 3),
            "test_batch_total_seconds": round(test_elapsed, 3),
            "test_batch_crops_per_sec": round(len(test_rows) / max(test_elapsed, 1e-6), 1),
        },
        "calibration_on_val": {
            "selection_rule": selection_rule,
            "calibrated_threshold": calibrated_threshold,
            "selected_val_metrics": best_val,
            "val_threshold_sweep": val_sweep,
            "val_heuristic_v2": compute_metrics(val_true, val_heur),
            "val_model_raw": compute_metrics(val_true, [lbl for lbl, _ in val_raw_preds]),
        },
        "held_out_test_results": {
            "heuristic_v2": compute_metrics(test_true, test_heur),
            "model_raw": compute_metrics(test_true, test_raw_labels),
            "model_calibrated": compute_metrics(test_true, test_cal_labels),
            "model_calibrated_unclipped": compute_metrics(test_true, test_cal_unclipped_labels),
            "test_selective_curve_readonly": test_selective_curve,
            "per_camera": per_camera,
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate cattle posture classifier on camera-grouped splits.")
    parser.add_argument("--dataset-root", type=Path, default=Path("datasets/cattle_posture"))
    parser.add_argument("--model-path", type=Path, default=Path("models/cattle_posture_best.pt"))
    parser.add_argument("--output-path", type=Path, default=Path("models/cattle_posture_eval_report.json"))
    parser.add_argument("--device", type=str, default="cpu")
    parser.add_argument("--imgsz", type=int, default=160)
    args = parser.parse_args()

    report = evaluate_all(
        dataset_root=args.dataset_root,
        model_path=args.model_path,
        output_path=args.output_path,
        device=args.device,
        imgsz=args.imgsz,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
