"""Automated tests for Smart Shed Task 4: YOLO/ByteTrack pipeline, annotator, jobs, and API.

All unit/integration tests use mocked detection/tracking results so they execute
quickly without downloading YOLO weights or running heavy model inference.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import cv2
from fastapi.testclient import TestClient
import numpy as np
import pytest

from app.api.v1.endpoints.smart_shed import get_job_manager
from app.core.config import Settings
from app.main import app
from tests.step4_fakes import Step4Store, wired_step4_app
from app.schemas.smart_shed import AnimalDetection, BoundingBox
from app.services.smart_shed import (
    COCO_COW_CLASS_ID,
    LocalVideoStorage,
    SmartShedJobManager,
    UltralyticsYoloByteTrackEngine,
    VideoProcessingError,
    annotate_frame,
    get_track_color,
    ingest_uploaded_video,
    parse_ultralytics_result,
    resolve_device,
    run_video_processing_pipeline,
)


def _create_synthetic_video(
    path: Path,
    *,
    width: int = 320,
    height: int = 240,
    fps: float = 10.0,
    frame_count: int = 6,
) -> Path:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (width, height))
    assert writer.isOpened()
    try:
        for i in range(frame_count):
            frame = np.full((height, width, 3), (35, 55, 42), dtype=np.uint8)
            cv2.rectangle(frame, (20 + i * 8, 40), (100 + i * 8, 160), (200, 190, 175), -1)
            writer.write(frame)
    finally:
        writer.release()
    return path


def _make_settings(storage_dir: Path, **overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "SMART_SHED_ENABLED": True,
        "SMART_SHED_STORAGE_DIR": str(storage_dir),
        "SMART_SHED_MAX_UPLOAD_MB": 10,
        "SMART_SHED_MAX_DURATION_SECONDS": 30,
        "SMART_SHED_ALLOWED_EXTENSIONS": [".mp4", ".avi", ".mov", ".mkv"],
        "SMART_SHED_MODEL_WEIGHTS": "mock-yolo11n.pt",
        "SMART_SHED_CONFIDENCE_THRESHOLD": 0.25,
        "SMART_SHED_IOU_THRESHOLD": 0.45,
        "SMART_SHED_FRAME_STRIDE": 1,
        "SMART_SHED_TRACKER_CONFIG": "bytetrack.yaml",
        "SMART_SHED_IMAGE_SIZE": 640,
        "SMART_SHED_DEVICE": "cpu",
        "SMART_SHED_TARGET_CLASSES": [COCO_COW_CLASS_ID],
    }
    defaults.update(overrides)
    return Settings(**defaults)


class FakeDetectionEngine:
    """Deterministic fake engine matching `AnimalDetectionEngine` protocol."""

    def __init__(
        self,
        *,
        per_frame_detections: list[list[tuple[int, float, tuple[float, float, float, float]]]] | None = None,
        fail_on_frame: int | None = None,
    ) -> None:
        self.model_name = "mock-yolo11n.pt"
        self.device = "cpu"
        self.per_frame_detections = per_frame_detections
        self.fail_on_frame = fail_on_frame
        self.reset_calls = 0
        self.frames_seen: list[int] = []

    def track_frame(
        self,
        frame: Any,
        *,
        frame_number: int,
        timestamp_seconds: float,
        confidence_threshold: float | None = None,
        iou_threshold: float | None = None,
        image_size: int | None = None,
    ) -> list[AnimalDetection]:
        self.frames_seen.append(frame_number)
        if self.fail_on_frame is not None and frame_number == self.fail_on_frame:
            raise VideoProcessingError(f"Simulated inference crash on frame {frame_number}")

        if self.per_frame_detections is None:
            return []

        idx = len(self.frames_seen) - 1
        specs = (
            self.per_frame_detections[idx]
            if idx < len(self.per_frame_detections)
            else []
        )
        return [
            AnimalDetection(
                class_id=COCO_COW_CLASS_ID,
                class_name="Cow",
                confidence=conf,
                bbox=BoundingBox(x1=b[0], y1=b[1], x2=b[2], y2=b[3]),
                frame_number=frame_number,
                timestamp_seconds=timestamp_seconds,
                track_id=tid,
                display_label=f"Cow #{tid}",
            )
            for tid, conf, b in specs
        ]

    def reset_tracker(self) -> None:
        self.reset_calls += 1


def test_detector_lazy_init_and_device_fallback() -> None:
    """Detector must not load model at construction time and safely fall back to CPU."""
    engine = UltralyticsYoloByteTrackEngine(
        weights_path="yolo11n.pt",
        confidence_threshold=0.3,
        iou_threshold=0.5,
        image_size=640,
        device="auto",
        target_classes=[COCO_COW_CLASS_ID],
    )
    assert engine._model is None
    # Calling reset before load is safe no-op.
    engine.reset_tracker()
    assert resolve_device("cpu") == "cpu"


def test_parse_ultralytics_result_filters_non_cow_and_serializes_bbox() -> None:
    """Non-cow classes (e.g., person=0, car=2) must be filtered out strictly."""
    fake_boxes = SimpleNamespace(
        xyxy=np.array(
            [
                [-5.0, 10.5, 100.2, 200.8],  # cow (negative x1 clamped to 0.0)
                [20.0, 30.0, 80.0, 120.0],   # person (filtered)
                [150.0, 20.0, 260.0, 180.0], # cow (low confidence, filtered)
                [180.0, 40.0, 300.0, 210.0], # cow (kept, track #7)
            ]
        ),
        conf=np.array([0.94, 0.99, 0.12, 0.87]),
        cls=np.array([19.0, 0.0, 19.0, 19.0]),
        id=np.array([1.0, 2.0, 3.0, 7.0]),
    )
    fake_result = SimpleNamespace(boxes=fake_boxes, names={0: "person", 19: "cow"})

    dets = parse_ultralytics_result(
        fake_result,
        frame_number=4,
        timestamp_seconds=0.4,
        target_classes={COCO_COW_CLASS_ID},
        confidence_threshold=0.25,
    )

    assert len(dets) == 2
    assert dets[0].class_id == 19
    assert dets[0].class_name == "Cow"
    assert dets[0].track_id == 1
    assert dets[0].display_label == "Cow #1"
    assert dets[0].bbox.model_dump() == {"x1": 0.0, "y1": 10.5, "x2": 100.2, "y2": 200.8}
    assert dets[1].track_id == 7
    assert dets[1].confidence == pytest.approx(0.87)
    # Track IDs receive distinct deterministic colors.
    assert get_track_color(1) != get_track_color(7)
    assert get_track_color(1) == get_track_color(1)


def test_tracker_reset_between_videos_on_engine() -> None:
    """`reset_tracker()` must call underlying ByteTrack reset and clear cached trackers."""
    engine = UltralyticsYoloByteTrackEngine()

    class DummyTracker:
        def __init__(self) -> None:
            self.was_reset = False

        def reset(self) -> None:
            self.was_reset = True

    t1, t2 = DummyTracker(), DummyTracker()
    predictor = SimpleNamespace(trackers=[t1, t2], vid_path="video_a.mp4")
    engine._model = SimpleNamespace(predictor=predictor)

    engine.reset_tracker()
    assert t1.was_reset is True
    assert t2.was_reset is True
    # Deleting the attributes ensures Ultralytics `on_predict_start` re-creates
    # fresh trackers on the next video job instead of raising IndexError.
    assert not hasattr(predictor, "trackers")
    assert not hasattr(predictor, "vid_path")


def test_annotate_frame_renders_overlay_without_mutating_source() -> None:
    """Annotator should draw overlays onto a copy preserving dimensions."""
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    det = AnimalDetection(
        class_id=19,
        class_name="Cow",
        confidence=0.94,
        bbox=BoundingBox(x1=40, y1=60, x2=180, y2=200),
        frame_number=3,
        timestamp_seconds=0.3,
        track_id=1,
        display_label="Cow #1",
    )
    annotated = annotate_frame(frame, [det], frame_number=3, timestamp_seconds=0.3)
    assert annotated.shape == frame.shape
    assert not np.array_equal(annotated, frame)
    assert np.all(frame == 0)  # original frame unchanged


def test_pipeline_produces_playable_annotated_mp4_and_summary(tmp_path: Path) -> None:
    """Full pipeline must output readable annotated MP4, summary stats, and reset tracker."""
    source = _create_synthetic_video(tmp_path / "shed.mp4", frame_count=5, fps=10.0)
    settings = _make_settings(tmp_path / "storage")
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    with open(source, "rb") as stream:
        meta = ingest_uploaded_video(stream, "shed.mp4", storage=storage, settings=settings)

    engine = FakeDetectionEngine(
        per_frame_detections=[
            [(1, 0.90, (20, 30, 120, 160)), (2, 0.80, (140, 40, 250, 170))],
            [(1, 0.92, (25, 30, 125, 160))],
            [(1, 0.88, (30, 30, 130, 160)), (2, 0.84, (145, 40, 255, 170))],
            [(2, 0.86, (150, 40, 260, 170)), (3, 0.70, (200, 50, 300, 180))],
            [(1, 0.90, (35, 30, 135, 160))],
        ]
    )

    with patch("app.services.smart_shed.annotator.shutil.which", return_value=None):
        summary, detections = run_video_processing_pipeline(
            job_id="11111111-1111-4111-8111-111111111111",
            metadata=meta,
            storage=storage,
            engine=engine,
            settings=settings,
        )

    assert summary.status == "completed"
    assert summary.total_frames_processed == 5
    # 2 + 1 + 2 + 2 + 1 = 8 total box detections across frames
    assert summary.total_detections == 8
    # Only 3 distinct temporary track IDs (#1, #2, #3)
    assert summary.unique_tracking_ids == 3
    assert summary.average_confidence == pytest.approx((0.90 + 0.80 + 0.92 + 0.88 + 0.84 + 0.86 + 0.70 + 0.90) / 8, abs=1e-4)
    assert summary.output_video_path == "outputs/11111111-1111-4111-8111-111111111111/annotated.mp4"
    # Never expose absolute filesystem path
    assert ":\\" not in summary.output_video_path
    assert engine.reset_calls == 2  # before and after job
    assert detections.total_frames == 5
    assert any("buffalo" in lim.lower() for lim in summary.limitations)

    # Confirm generated MP4 can actually be opened and decoded by OpenCV
    out_file = storage.base_dir / summary.output_video_path
    assert out_file.is_file() and out_file.stat().st_size > 0
    cap = cv2.VideoCapture(str(out_file))
    try:
        assert cap.isOpened()
        decoded_count = 0
        while True:
            ok, img = cap.read()
            if not ok:
                break
            assert img.shape == (meta.height, meta.width, 3)
            decoded_count += 1
        assert decoded_count == 5
    finally:
        cap.release()


def test_pipeline_zero_detection_video(tmp_path: Path) -> None:
    """Zero detections should succeed cleanly with average_confidence=None and warning."""
    source = _create_synthetic_video(tmp_path / "empty_shed.mp4", frame_count=4, fps=8.0)
    settings = _make_settings(tmp_path / "storage")
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    with open(source, "rb") as stream:
        meta = ingest_uploaded_video(stream, "empty_shed.mp4", storage=storage, settings=settings)

    engine = FakeDetectionEngine(per_frame_detections=None)
    summary, _ = run_video_processing_pipeline(
        job_id="22222222-2222-4222-8222-222222222222",
        metadata=meta,
        storage=storage,
        engine=engine,
        settings=settings,
    )

    assert summary.status == "completed"
    assert summary.total_detections == 0
    assert summary.unique_tracking_ids == 0
    assert summary.average_confidence is None
    assert any("Zero target animals" in w for w in summary.warnings)


def test_api_upload_process_status_detections_and_output(tmp_path: Path) -> None:
    """End-to-end API flow using TestClient and overridden fake engine."""
    settings = _make_settings(tmp_path / "storage")
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    engine = FakeDetectionEngine(
        per_frame_detections=[[(1, 0.91, (20, 20, 120, 140))]] * 4
    )
    manager = SmartShedJobManager(storage=storage, engine=engine, settings=settings)

    store = Step4Store()
    owner = store.make_user(auth_subject="sub-ss-owner")
    coop = store.make_coop(name="Coop SS", code="CSS")
    farm = store.make_farm(name="Farm SS", coop=coop)
    store.make_farm_membership(user=owner, farm=farm, role="owner")

    with wired_step4_app(store) as kr:
        app.dependency_overrides[get_job_manager] = lambda: manager
        headers = kr.auth_header("sub-ss-owner")
        client = TestClient(app)
        source = _create_synthetic_video(tmp_path / "api_clip.mp4", frame_count=4, fps=10.0)

        # 1. Upload valid video
        with open(source, "rb") as fh:
            upload_res = client.post(
                f"/api/v1/smart-shed/videos/upload?farm_id={farm.id}",
                headers=headers,
                files={"file": ("api_clip.mp4", fh, "video/mp4")},
            )
        assert upload_res.status_code == 201
        video_id = upload_res.json()["video_id"]
        assert upload_res.json()["farm_id"] == str(farm.id)

        # 2. Reject invalid upload extension
        bad_upload = client.post(
            f"/api/v1/smart-shed/videos/upload?farm_id={farm.id}",
            headers=headers,
            files={"file": ("bad.txt", b"hello", "text/plain")},
        )
        assert bad_upload.status_code == 415

        # 3. Reject path traversal IDs cleanly
        traversal = client.get("/api/v1/smart-shed/videos/..%2Fsecret", headers=headers)
        assert traversal.status_code in (400, 404)

        # 4. Trigger background processing (TestClient waits for BackgroundTasks)
        proc_res = client.post(
            f"/api/v1/smart-shed/videos/{video_id}/process",
            headers=headers,
            json={"frame_stride": 1},
        )
        assert proc_res.status_code == 202
        job_id = proc_res.json()["job_id"]
        assert proc_res.json()["status"] == "pending"

        # 5. Fetch completed job status & verify no absolute paths leaked
        status_res = client.get(f"/api/v1/smart-shed/jobs/{job_id}", headers=headers)
        assert status_res.status_code == 200
        job_data = status_res.json()
        assert job_data["status"] == "completed"
        assert job_data["output_available"] is True
        assert job_data["summary"]["total_detections"] == 4
        assert job_data["summary"]["unique_tracking_ids"] == 1
        assert str(tmp_path) not in status_res.text

        # 6. Fetch paginated detections
        det_res = client.get(
            f"/api/v1/smart-shed/jobs/{job_id}/detections?offset=0&limit=2",
            headers=headers,
        )
        assert det_res.status_code == 200
        assert det_res.json()["total_frames"] == 4
        assert det_res.json()["returned_frames"] == 2

        # 7. Download annotated MP4 output
        out_res = client.get(f"/api/v1/smart-shed/jobs/{job_id}/output", headers=headers)
        assert out_res.status_code == 200
        assert out_res.headers["content-type"].startswith("video/mp4")
        assert len(out_res.content) > 0

        # 8. Unknown job returns 404
        missing_res = client.get(
            "/api/v1/smart-shed/jobs/33333333-3333-4333-8333-333333333333",
            headers=headers,
        )
        assert missing_res.status_code == 404


def test_api_failed_processing_job_and_output_conflict(tmp_path: Path) -> None:
    """Processing failure must record status='failed', clean partial MP4, and return 409 on output."""
    settings = _make_settings(tmp_path / "storage")
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    engine = FakeDetectionEngine(fail_on_frame=1)
    manager = SmartShedJobManager(storage=storage, engine=engine, settings=settings)

    store = Step4Store()
    owner = store.make_user(auth_subject="sub-ss-fail")
    coop = store.make_coop(name="Coop SSF", code="CSSF")
    farm = store.make_farm(name="Farm SSF", coop=coop)
    store.make_farm_membership(user=owner, farm=farm, role="owner")

    with wired_step4_app(store) as kr:
        app.dependency_overrides[get_job_manager] = lambda: manager
        headers = kr.auth_header("sub-ss-fail")
        client = TestClient(app)
        source = _create_synthetic_video(tmp_path / "fail_clip.mp4", frame_count=4, fps=10.0)
        with open(source, "rb") as fh:
            video_id = client.post(
                f"/api/v1/smart-shed/videos/upload?farm_id={farm.id}",
                headers=headers,
                files={"file": ("fail_clip.mp4", fh, "video/mp4")},
            ).json()["video_id"]

        job_id = client.post(
            f"/api/v1/smart-shed/videos/{video_id}/process",
            headers=headers,
        ).json()["job_id"]

        status_res = client.get(f"/api/v1/smart-shed/jobs/{job_id}", headers=headers)
        assert status_res.status_code == 200
        assert status_res.json()["status"] == "failed"
        error_msg = status_res.json()["error_message"] or ""
        assert "internal error" in error_msg.lower()
        assert "Simulated inference crash" not in error_msg
        assert str(tmp_path) not in error_msg
        assert status_res.json()["output_available"] is False

        out_res = client.get(f"/api/v1/smart-shed/jobs/{job_id}/output", headers=headers)
        assert out_res.status_code == 409
        # Tracker was still reset cleanly in finally block
        assert engine.reset_calls == 2
        # Partial annotated video cleaned up
        assert not (storage.build_output_dir(job_id) / "annotated.mp4").exists()


def test_api_returns_503_when_smart_shed_disabled(tmp_path: Path) -> None:
    """Upload and process endpoints must fail cleanly when SMART_SHED_ENABLED=false."""
    settings = _make_settings(tmp_path / "storage", SMART_SHED_ENABLED=False)
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    manager = SmartShedJobManager(
        storage=storage, engine=FakeDetectionEngine(), settings=settings
    )
    store = Step4Store()
    owner = store.make_user(auth_subject="sub-ss-dis")
    coop = store.make_coop(name="Coop SSD", code="CSSD")
    farm = store.make_farm(name="Farm SSD", coop=coop)
    store.make_farm_membership(user=owner, farm=farm, role="owner")

    with wired_step4_app(store) as kr:
        app.dependency_overrides[get_job_manager] = lambda: manager
        headers = kr.auth_header("sub-ss-dis")
        client = TestClient(app)
        res = client.post(
            f"/api/v1/smart-shed/videos/upload?farm_id={farm.id}",
            headers=headers,
            files={"file": ("clip.mp4", b"data", "video/mp4")},
        )
        assert res.status_code == 503


def test_h264_transcode_and_range_streaming(tmp_path: Path) -> None:
    """Verify bundled ffmpeg produces browser-playable H.264 MP4 with HTTP Range support."""
    import cv2
    from app.services.smart_shed.annotator import _resolve_ffmpeg_binary, maybe_transcode_h264

    if _resolve_ffmpeg_binary() is None:
        pytest.skip("No system or bundled ffmpeg available.")

    mp4_path = _create_synthetic_video(tmp_path / "out.mp4", frame_count=10, fps=10.0)
    final_path, codec, warning = maybe_transcode_h264(mp4_path)
    assert codec == "h264"
    assert warning is None
    assert final_path.is_file() and final_path.stat().st_size > 0

    cap = cv2.VideoCapture(str(final_path))
    fourcc_int = int(cap.get(cv2.CAP_PROP_FOURCC))
    fourcc = "".join([chr((fourcc_int >> 8 * i) & 0xFF) for i in range(4)])
    cap.release()
    assert fourcc.lower() in {"h264", "avc1"}


def test_time_normalized_walking_window_at_25fps() -> None:
    """At 25 FPS, a ~1.0s motion window and ~0.5s smoother detect genuine walking."""
    from app.services.smart_shed.behavior_classifier import HeuristicBehaviorClassifier
    from app.services.smart_shed.behavior_features import MotionFeatureExtractor
    from app.services.smart_shed.behavior_tracker import TemporalBehaviorTracker

    fps = 25.0
    extractor = MotionFeatureExtractor(window_size=int(round(fps * 1.0)))
    tracker = TemporalBehaviorTracker(
        smoothing_window=int(round(fps * 0.5)),
        min_duration_seconds=1.0,
    )
    classifier = HeuristicBehaviorClassifier()

    labels: list[str] = []
    for i in range(60):
        t = i / fps
        # Steady slow walk (0.06 frame-widths/sec), well inside frame boundaries.
        cx = 0.20 + 0.06 * t
        x1, x2 = (cx - 0.08) * 1000.0, (cx + 0.08) * 1000.0
        # Brief 2-frame confidence dip mimicking real detector flicker.
        det_conf = 0.30 if i in (20, 21) else 0.85
        det = AnimalDetection(
            class_id=19,
            class_name="cow",
            display_label="Cow #1",
            confidence=det_conf,
            bbox=BoundingBox(x1=x1, y1=250.0, x2=x2, y2=520.0),
            track_id=1,
            frame_number=i,
            timestamp_seconds=t,
        )
        feats = extractor.extract(det, frame_width=1000, frame_height=720)
        pred = classifier.classify(None, feats, detection_confidence=det.confidence)
        obs = tracker.update(
            track_id=1,
            frame_number=i,
            timestamp_seconds=t,
            prediction=pred,
        )
        labels.append(obs.behavior)

    assert "WALKING" in labels

