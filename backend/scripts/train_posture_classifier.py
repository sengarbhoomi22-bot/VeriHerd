"""Train a lightweight YOLO11n-cls cattle posture classifier (LYING vs STANDING).

Key design guarantees:
- Strict camera-grouped dataset splits from `prepare_posture_dataset.py` (train/val/test).
- Class imbalance handled via deterministic hardlink/copy oversampling of the minority
  class (`STANDING`) inside a separate `train_balanced/` directory derived ONLY from
  `crops/train/` — `val` and `test` are NEVER touched or oversampled.
- Conservative, posture-preserving augmentations:
  - `fliplr=0.5` (horizontal mirror preserves upright/recumbent posture).
  - `flipud=0.0` (vertical flip disabled — destroys gravity/leg-orientation cues).
  - `auto_augment=None` (disables aggressive RandAugment rotations/shears).
  - Mild brightness/saturation/translation/scale jitter (`hsv_v`, `hsv_s`, `scale`).
- Keeps training code strictly separate from the FastAPI runtime.
- Saves best validation checkpoint to `backend/models/cattle_posture_best.pt` (gitignored)
  plus JSON training config & metrics report.

Usage (Windows CMD, from `backend/`):
    .venv\\Scripts\\python.exe scripts\\train_posture_classifier.py --epochs 15 --imgsz 160
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import shutil
import time
from typing import Any


def build_balanced_train_dir(
    *,
    dataset_root: Path,
    balanced_root: Path,
    seed: int = 42,
    target_ratio: float = 1.0,
) -> dict[str, Any]:
    """Create a classification folder using oversampled `train/` and untouched `val/`.

    Uses NTFS hardlinks where supported (zero extra disk space) with fallback to copy.
    Only `train/` is oversampled; `val/` is linked verbatim without modification.
    """
    train_src = dataset_root / "crops" / "train"
    val_src = dataset_root / "crops" / "val"
    if not train_src.is_dir() or not val_src.is_dir():
        raise FileNotFoundError(
            f"Expected {train_src} and {val_src}. Run prepare_posture_dataset.py first."
        )

    if balanced_root.exists():
        shutil.rmtree(balanced_root)

    def _link_or_copy(src: Path, dst: Path) -> None:
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)

    rng = random.Random(seed)
    class_dirs = sorted([d for d in train_src.iterdir() if d.is_dir()])
    class_files: dict[str, list[Path]] = {
        d.name: sorted(d.glob("*.jpg")) for d in class_dirs
    }
    max_count = max(len(files) for files in class_files.values())
    target_min = int(round(max_count * target_ratio))

    train_stats: dict[str, dict[str, int]] = {}
    for cls_name, files in class_files.items():
        dst_dir = balanced_root / "train" / cls_name
        dst_dir.mkdir(parents=True, exist_ok=True)
        for idx, src in enumerate(files):
            _link_or_copy(src, dst_dir / src.name)
        added = 0
        if len(files) < target_min and len(files) > 0:
            needed = target_min - len(files)
            extras = [rng.choice(files) for _ in range(needed)]
            for idx, src in enumerate(extras):
                _link_or_copy(src, dst_dir / f"os_{idx:05d}__{src.name}")
                added += 1
        train_stats[cls_name] = {
            "original": len(files),
            "oversampled_added": added,
            "final": len(files) + added,
        }

    # Val stays strictly untouched (1:1 mirror of crops/val).
    val_stats: dict[str, int] = {}
    for d in sorted([p for p in val_src.iterdir() if p.is_dir()]):
        dst_dir = balanced_root / "val" / d.name
        dst_dir.mkdir(parents=True, exist_ok=True)
        files = sorted(d.glob("*.jpg"))
        for src in files:
            _link_or_copy(src, dst_dir / src.name)
        val_stats[d.name] = len(files)

    return {
        "balanced_root": str(balanced_root),
        "target_ratio": target_ratio,
        "seed": seed,
        "train_stats": train_stats,
        "val_stats": val_stats,
    }


def train_posture_model(
    *,
    dataset_root: Path,
    base_model: str = "yolo11n-cls.pt",
    output_model_path: Path = Path("models/cattle_posture_best.pt"),
    report_path: Path = Path("models/cattle_posture_train_report.json"),
    runs_dir: Path = Path("runs/posture_cls"),
    run_name: str = "yolo11n_cls_v1",
    epochs: int = 15,
    imgsz: int = 160,
    batch: int = 64,
    patience: int = 5,
    lr0: float = 0.001,
    seed: int = 42,
    device: str = "cpu",
    workers: int = 0,
    oversample_ratio: float = 1.0,
) -> dict[str, Any]:
    """Run transfer-learning fine-tuning with YOLO11n-cls and save best checkpoint."""
    import torch
    import ultralytics
    from ultralytics import YOLO

    balanced_root = dataset_root / "ultralytics_balanced"
    balance_info = build_balanced_train_dir(
        dataset_root=dataset_root,
        balanced_root=balanced_root,
        seed=seed,
        target_ratio=oversample_ratio,
    )

    torch.manual_seed(seed)
    start_time = time.perf_counter()

    model = YOLO(base_model)
    results = model.train(
        data=str(balanced_root.resolve()),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        patience=patience,
        optimizer="AdamW",
        lr0=lr0,
        lrf=0.05,
        weight_decay=0.0005,
        warmup_epochs=1.0,
        seed=seed,
        deterministic=True,
        device=device,
        workers=workers,
        project=str(runs_dir.resolve()),
        name=run_name,
        exist_ok=True,
        verbose=False,
        plots=True,
        # Conservative posture-preserving augmentations:
        fliplr=0.5,       # Left/right mirror preserves standing vs lying posture.
        flipud=0.0,       # NEVER flip vertically (destroys gravity cue).
        degrees=0.0,      # Do not rotate upright cattle onto their side.
        auto_augment=None,
        erasing=0.1,      # Mild random erasing simulates minor occlusion.
        hsv_h=0.015,
        hsv_s=0.35,
        hsv_v=0.35,
        scale=0.15,
        translate=0.05,
    )
    elapsed_sec = round(time.perf_counter() - start_time, 2)

    save_dir = Path(results.save_dir)
    best_src = save_dir / "weights" / "best.pt"
    if not best_src.is_file():
        raise FileNotFoundError(f"Training completed without best checkpoint: {best_src}")

    output_model_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_src, output_model_path)

    # Read per-epoch CSV metrics written by Ultralytics.
    results_csv = save_dir / "results.csv"
    epoch_history: list[dict[str, str]] = []
    if results_csv.is_file():
        import csv

        with results_csv.open("r", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                epoch_history.append({k.strip(): v.strip() for k, v in row.items()})

    # Inspect trained checkpoint class mapping & size.
    best_model = YOLO(str(output_model_path))
    ckpt_names = dict(best_model.names) if hasattr(best_model, "names") else {}
    size_bytes = output_model_path.stat().st_size

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "base_model": base_model,
        "output_model_path": str(output_model_path),
        "checkpoint_size_bytes": size_bytes,
        "checkpoint_size_mb": round(size_bytes / (1024 * 1024), 3),
        "class_names": ckpt_names,
        "ultralytics_version": ultralytics.__version__,
        "torch_version": torch.__version__,
        "cuda_available": bool(torch.cuda.is_available()),
        "device": device,
        "hyperparameters": {
            "epochs": epochs,
            "imgsz": imgsz,
            "batch": batch,
            "patience": patience,
            "optimizer": "AdamW",
            "lr0": lr0,
            "lrf": 0.05,
            "weight_decay": 0.0005,
            "seed": seed,
            "fliplr": 0.5,
            "flipud": 0.0,
            "degrees": 0.0,
            "auto_augment": None,
            "erasing": 0.1,
            "hsv_h": 0.015,
            "hsv_s": 0.35,
            "hsv_v": 0.35,
            "scale": 0.15,
            "translate": 0.05,
        },
        "class_balancing": balance_info,
        "training_time_seconds": elapsed_sec,
        "ultralytics_save_dir": str(save_dir),
        "epoch_history": epoch_history,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Train YOLO11n-cls cattle posture classifier.")
    parser.add_argument("--dataset-root", type=Path, default=Path("datasets/cattle_posture"))
    parser.add_argument("--base-model", type=str, default="yolo11n-cls.pt")
    parser.add_argument("--output-model", type=Path, default=Path("models/cattle_posture_best.pt"))
    parser.add_argument("--report-path", type=Path, default=Path("models/cattle_posture_train_report.json"))
    parser.add_argument("--runs-dir", type=Path, default=Path("runs/posture_cls"))
    parser.add_argument("--run-name", type=str, default="yolo11n_cls_v1")
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--imgsz", type=int, default=160)
    parser.add_argument("--batch", type=int, default=64)
    parser.add_argument("--patience", type=int, default=5)
    parser.add_argument("--lr0", type=float, default=0.001)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", type=str, default="cpu")
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--oversample-ratio", type=float, default=1.0)
    args = parser.parse_args()

    report = train_posture_model(
        dataset_root=args.dataset_root,
        base_model=args.base_model,
        output_model_path=args.output_model,
        report_path=args.report_path,
        runs_dir=args.runs_dir,
        run_name=args.run_name,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        patience=args.patience,
        lr0=args.lr0,
        seed=args.seed,
        device=args.device,
        workers=args.workers,
        oversample_ratio=args.oversample_ratio,
    )
    print(json.dumps({k: v for k, v in report.items() if k != "epoch_history"}, indent=2))
    print(f"Epochs logged: {len(report['epoch_history'])}")


if __name__ == "__main__":
    main()
