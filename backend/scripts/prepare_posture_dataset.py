"""Reproducible cattle posture crop preparation and camera-grouped dataset splitter.

Source dataset:
- Zenodo DOI `10.5281/zenodo.20426189` (CowAnalysis_Dataset.zip), CC BY 4.0.
- Original Roboflow `train/` and `valid/` folders leak EVERY camera sequence across
  both splits. This script IGNORES the original split folders and pools all 769
  source images before performing a strict camera-grouped stratified split.

Class mapping (preserved from source annotations):
- `0` -> `LYING`
- `1` -> `STANDING`

Outputs under `--output-dir` (default: `backend/datasets/cattle_posture`):
- `crops/train/{LYING,STANDING}/*.jpg`
- `crops/val/{LYING,STANDING}/*.jpg`
- `crops/test/{LYING,STANDING}/*.jpg`
- `manifest.csv` — complete per-crop metadata manifest
- `splits.json` — exact camera-to-split assignment & class statistics
- `prep_report.json` — kept/rejected counts, reasons, duplicate/near-duplicate checks

Usage (Windows CMD, from `backend/`):
    .venv\\Scripts\\python.exe scripts\\prepare_posture_dataset.py
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
from typing import Any
import zipfile

import cv2
import numpy as np

CLASS_NAMES: dict[int, str] = {
    0: "LYING",
    1: "STANDING",
}

DATASET_SOURCE = "zenodo:10.5281/zenodo.20426189 (CC BY 4.0)"

# Strict camera-grouped stratified split (7 train / 2 val / 2 test).
# Both lying-heavy (~20-39% standing) and standing-heavy (~59-83% standing) cameras
# are represented in every split, and BarnCam-01-06 (source of barncam_real_cows.mp4)
# is strictly held out in TEST so Task 6.1 vs Task 6.2 comparison has zero leakage.
DEFAULT_CAMERA_SPLITS: dict[str, str] = {
    "BarnCam-01-01": "train",
    "BarnCam-01-03": "train",
    "BarnCam-01-04": "train",
    "BarnCam-01-05": "train",
    "BarnCam-01-07": "train",
    "BarnCam-01-09": "train",
    "BarnCam-01-10": "train",
    "BarnCam-01-02": "val",
    "BarnCam-01-08": "val",
    "BarnCam-01-06": "test",
    "BarnCam-01-11": "test",
}

_CAMERA_RE = re.compile(r"(BarnCam-\d+-\d+)")


def extract_camera_id(filename: str) -> str:
    """Extract canonical camera sequence identifier from a dataset image filename."""
    match = _CAMERA_RE.match(Path(filename).name)
    if match:
        return match.group(1)
    # Fallback: prefix before `_frame_` or first underscore segment.
    stem = Path(filename).stem
    return stem.split("_frame_")[0] if "_frame_" in stem else stem.split("_")[0]


def yolo_box_to_padded_pixel_crop(
    xc: float,
    yc: float,
    w: float,
    h: float,
    img_w: int,
    img_h: int,
    *,
    padding_ratio: float = 0.10,
    min_crop_dim: int = 20,
    min_crop_area: int = 600,
    edge_margin_norm: float = 0.015,
) -> tuple[tuple[int, int, int, int] | None, dict[str, Any], str | None]:
    """Convert normalized YOLO bbox to clipped, padded pixel crop coordinates.

    Returns `(coords, meta, reject_reason)` where `coords = (x1, y1, x2, y2)` or `None`
    when rejected.
    """
    if img_w <= 0 or img_h <= 0:
        return None, {}, "invalid_image_dimensions"

    if not all(np.isfinite([xc, yc, w, h])):
        return None, {}, "non_finite_bbox"

    if w <= 0.0 or h <= 0.0 or w > 1.2 or h > 1.2:
        return None, {}, "invalid_bbox_size"

    if xc < -0.1 or xc > 1.1 or yc < -0.1 or yc > 1.1:
        return None, {}, "bbox_center_out_of_bounds"

    raw_x1 = (xc - w / 2.0) * img_w
    raw_y1 = (yc - h / 2.0) * img_h
    raw_x2 = (xc + w / 2.0) * img_w
    raw_y2 = (yc + h / 2.0) * img_h

    raw_w = raw_x2 - raw_x1
    raw_h = raw_y2 - raw_y1
    if raw_w <= 1.0 or raw_h <= 1.0:
        return None, {}, "degenerate_raw_bbox"

    # Clipped unpadded bounds (to record edge clipping truthfully).
    ux1 = max(0.0, min(float(img_w), raw_x1))
    uy1 = max(0.0, min(float(img_h), raw_y1))
    ux2 = max(0.0, min(float(img_w), raw_x2))
    uy2 = max(0.0, min(float(img_h), raw_y2))

    if (ux2 - ux1) < min_crop_dim or (uy2 - uy1) < min_crop_dim:
        return None, {}, "too_small_dimension"
    if (ux2 - ux1) * (uy2 - uy1) < min_crop_area:
        return None, {}, "too_small_area"

    edge_clipped = (
        (ux1 / img_w) <= edge_margin_norm
        or (uy1 / img_h) <= edge_margin_norm
        or (ux2 / img_w) >= (1.0 - edge_margin_norm)
        or (uy2 / img_h) >= (1.0 - edge_margin_norm)
    )

    pad_x = raw_w * padding_ratio
    pad_y = raw_h * padding_ratio
    cx1 = max(0, min(img_w - 1, int(round(raw_x1 - pad_x))))
    cy1 = max(0, min(img_h - 1, int(round(raw_y1 - pad_y))))
    cx2 = max(cx1 + 1, min(img_w, int(round(raw_x2 + pad_x))))
    cy2 = max(cy1 + 1, min(img_h, int(round(raw_y2 + pad_y))))

    crop_w = cx2 - cx1
    crop_h = cy2 - cy1
    if crop_w < min_crop_dim or crop_h < min_crop_dim:
        return None, {}, "too_small_after_clip"
    if crop_w * crop_h < min_crop_area:
        return None, {}, "too_small_area_after_clip"

    meta = {
        "raw_x1": round(ux1, 2),
        "raw_y1": round(uy1, 2),
        "raw_x2": round(ux2, 2),
        "raw_y2": round(uy2, 2),
        "crop_x1": cx1,
        "crop_y1": cy1,
        "crop_x2": cx2,
        "crop_y2": cy2,
        "crop_w": crop_w,
        "crop_h": crop_h,
        "raw_aspect_ratio": round((ux2 - ux1) / max(uy2 - uy1, 1e-3), 4),
        "area_norm": round(((ux2 - ux1) * (uy2 - uy1)) / (img_w * img_h), 5),
        "edge_clipped": edge_clipped,
    }
    return (cx1, cy1, cx2, cy2), meta, None


def compute_dhash(image_bgr: np.ndarray, hash_size: int = 8) -> int:
    """Compute a 64-bit difference perceptual hash (dHash) for near-duplicate checks."""
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    diff = resized[:, 1:] > resized[:, :-1]
    value = 0
    for bit in diff.flatten():
        value = (value << 1) | int(bool(bit))
    return value


def hamming_distance(a: int, b: int) -> int:
    """Return Hamming distance between two integer bitmasks."""
    return (a ^ b).bit_count()


def verify_zero_split_leakage(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Assert zero camera, source image, and exact-hash leakage across splits."""
    cams_by_split: dict[str, set[str]] = defaultdict(set)
    imgs_by_split: dict[str, set[str]] = defaultdict(set)
    hashes_by_split: dict[str, set[str]] = defaultdict(set)
    classes_by_split: dict[str, set[str]] = defaultdict(set)

    for row in rows:
        sp = str(row["split"])
        cams_by_split[sp].add(str(row["camera_id"]))
        imgs_by_split[sp].add(str(row["original_image"]))
        hashes_by_split[sp].add(str(row["image_sha256"]))
        classes_by_split[sp].add(str(row["class_name"]))

    splits = sorted(cams_by_split.keys())
    camera_overlaps: list[str] = []
    image_overlaps: list[str] = []
    hash_overlaps: list[str] = []
    for i, s1 in enumerate(splits):
        for s2 in splits[i + 1 :]:
            c_ov = sorted(cams_by_split[s1] & cams_by_split[s2])
            if c_ov:
                camera_overlaps.append(f"{s1}&{s2}:{c_ov}")
            i_ov = sorted(imgs_by_split[s1] & imgs_by_split[s2])
            if i_ov:
                image_overlaps.append(f"{s1}&{s2}:{len(i_ov)}")
            h_ov = sorted(hashes_by_split[s1] & hashes_by_split[s2])
            if h_ov:
                hash_overlaps.append(f"{s1}&{s2}:{len(h_ov)}")

    missing_classes = {
        sp: sorted(set(CLASS_NAMES.values()) - classes_by_split[sp])
        for sp in splits
        if set(CLASS_NAMES.values()) - classes_by_split[sp]
    }

    if camera_overlaps:
        raise AssertionError(f"Camera leakage detected across splits: {camera_overlaps}")
    if image_overlaps:
        raise AssertionError(f"Image leakage detected across splits: {image_overlaps}")
    if hash_overlaps:
        raise AssertionError(f"Exact image-hash leakage detected across splits: {hash_overlaps}")
    if missing_classes:
        raise AssertionError(f"Splits missing posture classes: {missing_classes}")

    return {
        "camera_overlaps": camera_overlaps,
        "image_overlaps": image_overlaps,
        "hash_overlaps": hash_overlaps,
        "all_splits_have_both_classes": True,
        "splits_cameras": {sp: sorted(cams_by_split[sp]) for sp in splits},
    }


def prepare_dataset(
    *,
    zip_path: Path,
    output_dir: Path,
    camera_splits: dict[str, str] | None = None,
    padding_ratio: float = 0.10,
    min_crop_dim: int = 20,
    min_crop_area: int = 600,
    jpeg_quality: int = 95,
    near_dup_hamming: int = 2,
) -> dict[str, Any]:
    """Extract crops from Zenodo zip, check duplicates, and write split directories."""
    if not zip_path.is_file():
        raise FileNotFoundError(f"Dataset zip not found: {zip_path}")

    splits_map = camera_splits or dict(DEFAULT_CAMERA_SPLITS)
    crops_root = output_dir / "crops"
    for sp in ("train", "val", "test"):
        for cls_name in CLASS_NAMES.values():
            (crops_root / sp / cls_name).mkdir(parents=True, exist_ok=True)

    rejected_reasons: Counter[str] = Counter()
    manifest_rows: list[dict[str, Any]] = []
    seen_sha_to_meta: dict[str, tuple[str, str]] = {}
    image_dhashes: list[tuple[str, str, str, int]] = []  # (stem, cam, split, dhash)
    exact_dup_images: list[dict[str, str]] = []

    total_images = 0
    empty_label_images = 0
    unreadable_images = 0
    total_boxes_seen = 0
    unmapped_cameras: set[str] = set()

    with zipfile.ZipFile(zip_path, "r") as zf:
        img_entries: dict[str, str] = {}
        lbl_entries: dict[str, str] = {}
        for name in zf.namelist():
            if name.endswith("/"):
                continue
            parts = name.split("/")
            if len(parts) == 4 and parts[2] == "images" and name.lower().endswith((".jpg", ".jpeg", ".png")):
                img_entries[Path(parts[3]).stem] = name
            elif len(parts) == 4 and parts[2] == "labels" and name.lower().endswith(".txt"):
                lbl_entries[Path(parts[3]).stem] = name

        all_stems = sorted(set(img_entries.keys()) & set(lbl_entries.keys()))
        total_images = len(all_stems)

        for stem in all_stems:
            img_entry = img_entries[stem]
            lbl_entry = lbl_entries[stem]
            orig_filename = Path(img_entry).name
            camera_id = extract_camera_id(orig_filename)
            split = splits_map.get(camera_id)
            if split is None:
                unmapped_cameras.add(camera_id)
                continue

            raw_bytes = zf.read(img_entry)
            sha256 = hashlib.sha256(raw_bytes).hexdigest()
            if sha256 in seen_sha_to_meta:
                prev_img, prev_split = seen_sha_to_meta[sha256]
                exact_dup_images.append(
                    {
                        "image": orig_filename,
                        "split": split,
                        "duplicate_of": prev_img,
                        "duplicate_split": prev_split,
                    }
                )
            else:
                seen_sha_to_meta[sha256] = (orig_filename, split)

            arr = np.frombuffer(raw_bytes, dtype=np.uint8)
            image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if image is None or image.size == 0:
                unreadable_images += 1
                continue

            img_h, img_w = image.shape[:2]
            dhash = compute_dhash(image)
            image_dhashes.append((orig_filename, camera_id, split, dhash))

            label_text = zf.read(lbl_entry).decode("utf-8", errors="ignore")
            lines = [ln.strip() for ln in label_text.splitlines() if ln.strip()]
            if not lines:
                empty_label_images += 1
                continue

            for box_idx, line in enumerate(lines):
                total_boxes_seen += 1
                parts = line.split()
                if len(parts) < 5:
                    rejected_reasons["malformed_label_line"] += 1
                    continue
                try:
                    cls_id = int(parts[0])
                    xc, yc, bw, bh = (float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4]))
                except ValueError:
                    rejected_reasons["non_numeric_label_line"] += 1
                    continue

                if cls_id not in CLASS_NAMES:
                    rejected_reasons[f"unknown_class_{cls_id}"] += 1
                    continue

                coords, meta, reject_reason = yolo_box_to_padded_pixel_crop(
                    xc,
                    yc,
                    bw,
                    bh,
                    img_w,
                    img_h,
                    padding_ratio=padding_ratio,
                    min_crop_dim=min_crop_dim,
                    min_crop_area=min_crop_area,
                )
                if coords is None or reject_reason is not None:
                    rejected_reasons[reject_reason or "invalid_crop"] += 1
                    continue

                cx1, cy1, cx2, cy2 = coords
                crop = image[cy1:cy2, cx1:cx2]
                if crop.size == 0:
                    rejected_reasons["empty_crop_slice"] += 1
                    continue

                cls_name = CLASS_NAMES[cls_id]
                crop_name = f"{camera_id}__{stem}__b{box_idx:02d}.jpg"
                crop_rel = f"crops/{split}/{cls_name}/{crop_name}"
                crop_path = output_dir / crop_rel

                ok = cv2.imwrite(
                    str(crop_path),
                    crop,
                    [int(cv2.IMWRITE_JPEG_QUALITY), int(jpeg_quality)],
                )
                if not ok:
                    rejected_reasons["imwrite_failed"] += 1
                    continue

                manifest_rows.append(
                    {
                        "crop_filename": crop_rel,
                        "original_image": orig_filename,
                        "camera_id": camera_id,
                        "split": split,
                        "original_class_id": cls_id,
                        "class_name": cls_name,
                        "img_w": img_w,
                        "img_h": img_h,
                        "yolo_xc": round(xc, 6),
                        "yolo_yc": round(yc, 6),
                        "yolo_w": round(bw, 6),
                        "yolo_h": round(bh, 6),
                        **meta,
                        "image_sha256": sha256,
                        "dataset_source": DATASET_SOURCE,
                    }
                )

    if unmapped_cameras:
        raise ValueError(f"Unmapped camera IDs encountered: {sorted(unmapped_cameras)}")

    # Check near-duplicate pairs ONLY across different splits (leakage risk).
    cross_split_near_dups: list[dict[str, Any]] = []
    within_cam_near_dups = 0
    for i in range(len(image_dhashes)):
        img_a, cam_a, sp_a, h_a = image_dhashes[i]
        for j in range(i + 1, len(image_dhashes)):
            img_b, cam_b, sp_b, h_b = image_dhashes[j]
            dist = hamming_distance(h_a, h_b)
            if dist <= near_dup_hamming:
                if sp_a != sp_b:
                    cross_split_near_dups.append(
                        {
                            "image_a": img_a,
                            "camera_a": cam_a,
                            "split_a": sp_a,
                            "image_b": img_b,
                            "camera_b": cam_b,
                            "split_b": sp_b,
                            "dhash_hamming": dist,
                        }
                    )
                elif cam_a == cam_b:
                    within_cam_near_dups += 1

    leakage_check = verify_zero_split_leakage(manifest_rows)

    # Write manifest CSV.
    manifest_path = output_dir / "manifest.csv"
    fieldnames = list(manifest_rows[0].keys()) if manifest_rows else []
    with manifest_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(manifest_rows)

    # Compute split & per-camera stats.
    split_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"LYING": 0, "STANDING": 0, "total": 0})
    split_images: dict[str, set[str]] = defaultdict(set)
    camera_counts: dict[str, dict[str, Any]] = {}
    for row in manifest_rows:
        sp = row["split"]
        cn = row["class_name"]
        cam = row["camera_id"]
        split_counts[sp][cn] += 1
        split_counts[sp]["total"] += 1
        split_images[sp].add(row["original_image"])
        if cam not in camera_counts:
            camera_counts[cam] = {"split": sp, "LYING": 0, "STANDING": 0, "total": 0, "edge_clipped": 0}
        camera_counts[cam][cn] += 1
        camera_counts[cam]["total"] += 1
        if row["edge_clipped"]:
            camera_counts[cam]["edge_clipped"] += 1

    splits_payload = {
        "dataset_source": DATASET_SOURCE,
        "class_names": CLASS_NAMES,
        "camera_splits": splits_map,
        "split_image_counts": {sp: len(split_images[sp]) for sp in ("train", "val", "test")},
        "split_crop_counts": {sp: dict(split_counts[sp]) for sp in ("train", "val", "test")},
        "camera_crop_counts": dict(sorted(camera_counts.items())),
        "leakage_verification": leakage_check,
    }
    (output_dir / "splits.json").write_text(json.dumps(splits_payload, indent=2), encoding="utf-8")

    report = {
        "dataset_source": DATASET_SOURCE,
        "zip_path": zip_path.name,
        "padding_ratio": padding_ratio,
        "min_crop_dim": min_crop_dim,
        "min_crop_area": min_crop_area,
        "total_images_paired": total_images,
        "empty_label_images": empty_label_images,
        "unreadable_images": unreadable_images,
        "total_boxes_seen": total_boxes_seen,
        "total_crops_kept": len(manifest_rows),
        "total_crops_rejected": sum(rejected_reasons.values()),
        "rejected_reasons": dict(rejected_reasons),
        "exact_duplicate_images": exact_dup_images,
        "within_camera_near_duplicate_pairs": within_cam_near_dups,
        "cross_split_near_duplicate_pairs": cross_split_near_dups,
        "near_dup_hamming_threshold": near_dup_hamming,
        "split_crop_counts": {sp: dict(split_counts[sp]) for sp in ("train", "val", "test")},
        "split_image_counts": {sp: len(split_images[sp]) for sp in ("train", "val", "test")},
        "leakage_verification": leakage_check,
    }
    (output_dir / "prep_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare cattle posture crops with camera-grouped splits.")
    parser.add_argument(
        "--zip-path",
        type=Path,
        default=Path("data/smart_shed/verification/CowAnalysis_Dataset.zip"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("datasets/cattle_posture"),
    )
    parser.add_argument("--padding-ratio", type=float, default=0.10)
    parser.add_argument("--min-crop-dim", type=int, default=20)
    parser.add_argument("--min-crop-area", type=int, default=600)
    parser.add_argument("--jpeg-quality", type=int, default=95)
    parser.add_argument("--near-dup-hamming", type=int, default=2)
    args = parser.parse_args()

    report = prepare_dataset(
        zip_path=args.zip_path,
        output_dir=args.output_dir,
        padding_ratio=args.padding_ratio,
        min_crop_dim=args.min_crop_dim,
        min_crop_area=args.min_crop_area,
        jpeg_quality=args.jpeg_quality,
        near_dup_hamming=args.near_dup_hamming,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
