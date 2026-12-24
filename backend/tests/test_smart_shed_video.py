"""Automated tests for Smart Shed Task 3: storage, validation, and frame extraction."""

from __future__ import annotations

from datetime import timezone
import io
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import UUID

import cv2
import numpy as np
import pytest

from app.core.config import Settings
from app.services.smart_shed import (
    CorruptedVideoError,
    InvalidVideoIdError,
    InvalidVideoMetadataError,
    LocalVideoStorage,
    StorageError,
    UnsupportedVideoFormatError,
    UploadTooLargeError,
    VideoDurationExceededError,
    VideoFrameReader,
    ingest_uploaded_video,
    inspect_video,
    iter_video_frames,
    sanitize_original_filename,
    validate_video_extension,
    validate_video_id,
)


def _create_synthetic_video(
    path: Path,
    *,
    width: int = 160,
    height: int = 120,
    fps: float = 10.0,
    frame_count: int = 12,
    codec: str = "mp4v",
) -> Path:
    """Create a small deterministic synthetic video using OpenCV."""
    fourcc = cv2.VideoWriter_fourcc(*codec)
    writer = cv2.VideoWriter(str(path), fourcc, fps, (width, height))
    assert writer.isOpened(), f"Failed to initialize VideoWriter for {path}"
    try:
        for i in range(frame_count):
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            frame[:, :] = (20, 60, 40)
            # Draw a moving bright rectangle so each frame is visually distinct.
            x = (i * 10) % max(width - 20, 1)
            cv2.rectangle(frame, (x, 20), (x + 20, 60), (200, 220, 255), -1)
            writer.write(frame)
    finally:
        writer.release()
    assert path.is_file() and path.stat().st_size > 0
    return path


def _make_settings(storage_dir: Path, **overrides: Any) -> Settings:
    """Build isolated Settings pointing at pytest tmp_path."""
    defaults: dict[str, Any] = {
        "SMART_SHED_ENABLED": True,
        "SMART_SHED_STORAGE_DIR": str(storage_dir),
        "SMART_SHED_MAX_UPLOAD_MB": 5,
        "SMART_SHED_MAX_DURATION_SECONDS": 10,
        "SMART_SHED_ALLOWED_EXTENSIONS": [".mp4", ".avi", ".mov", ".mkv"],
        "SMART_SHED_FRAME_STRIDE": 1,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_valid_synthetic_video_ingest_and_metadata(tmp_path: Path) -> None:
    """Valid video should persist under UUID name with accurate UTC metadata."""
    source = _create_synthetic_video(
        tmp_path / "source.mp4", width=160, height=120, fps=10.0, frame_count=15
    )
    settings = _make_settings(tmp_path / "storage")
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)

    with open(source, "rb") as stream:
        meta = ingest_uploaded_video(
            stream,
            original_filename="Morning_Shed_Cam1.MP4",
            storage=storage,
            settings=settings,
        )

    # Server-generated canonical UUID
    assert str(UUID(meta.video_id)) == meta.video_id
    assert meta.original_filename == "Morning_Shed_Cam1.MP4"
    assert meta.stored_filename == f"{meta.video_id}.mp4"
    assert meta.file_size_bytes == source.stat().st_size
    assert meta.width == 160
    assert meta.height == 120
    assert meta.fps == pytest.approx(10.0, rel=0.05)
    assert meta.total_frame_count == 15
    assert meta.duration_seconds == pytest.approx(1.5, rel=0.05)
    assert meta.uploaded_at.tzinfo == timezone.utc

    # Separate directories created and no stray .tmp files left
    assert (storage.uploads_dir / meta.stored_filename).is_file()
    assert storage.outputs_dir.is_dir()
    assert list(storage.metadata_dir.glob("*.tmp")) == []

    # Round-trip atomic metadata load
    loaded = storage.load_metadata(meta.video_id)
    assert loaded == meta


def test_empty_file_rejected_and_cleaned_up(tmp_path: Path) -> None:
    """Zero-byte upload should raise CorruptedVideoError and leave no files."""
    settings = _make_settings(tmp_path / "storage")
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)

    with pytest.raises(CorruptedVideoError, match="empty"):
        ingest_uploaded_video(
            io.BytesIO(b""),
            original_filename="empty.mp4",
            storage=storage,
            settings=settings,
        )

    assert list(storage.uploads_dir.iterdir()) == []
    assert list(storage.metadata_dir.iterdir()) == []


@pytest.mark.parametrize("bad_name", ["notes.txt", "script.py", "clip.exe", "no_extension", ".mp4"])
def test_unsupported_extension_rejected(tmp_path: Path, bad_name: str) -> None:
    """Unsupported or missing extensions must raise UnsupportedVideoFormatError."""
    with pytest.raises(UnsupportedVideoFormatError):
        validate_video_extension(bad_name, [".mp4", ".avi", ".mov", ".mkv"])


def test_corrupted_video_rejected_and_cleaned_up(tmp_path: Path) -> None:
    """Arbitrary non-video bytes disguised as .mp4 must be rejected and deleted."""
    settings = _make_settings(tmp_path / "storage")
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)

    with pytest.raises(CorruptedVideoError):
        ingest_uploaded_video(
            io.BytesIO(b"not a real mp4 file" * 50),
            original_filename="corrupt.mp4",
            storage=storage,
            settings=settings,
        )

    assert list(storage.uploads_dir.iterdir()) == []
    assert list(storage.metadata_dir.iterdir()) == []


def test_upload_size_limit_enforced_while_streaming(tmp_path: Path) -> None:
    """Oversized stream must abort before consuming the whole payload and clean up."""
    storage = LocalVideoStorage(tmp_path / "storage")

    class CountingOversizedStream(io.RawIOBase):
        def __init__(self, total_bytes: int) -> None:
            self.total_bytes = total_bytes
            self.bytes_read = 0

        def readable(self) -> bool:
            return True

        def read(self, size: int = -1) -> bytes:
            if self.bytes_read >= self.total_bytes:
                return b""
            step = self.total_bytes - self.bytes_read if size < 0 else min(size, self.total_bytes - self.bytes_read)
            self.bytes_read += step
            return b"x" * step

    max_bytes = 1024
    # Simulate a 50 MiB stream while capping at 1 KiB.
    stream = CountingOversizedStream(total_bytes=50 * 1024 * 1024)

    with pytest.raises(UploadTooLargeError):
        storage.save_upload_stream(
            stream,  # type: ignore[arg-type]
            ".mp4",
            max_bytes=max_bytes,
            chunk_size=256,
        )

    # Confirm streaming aborted right after crossing max_bytes + 1 byte.
    assert stream.bytes_read <= max_bytes + 1
    assert list(storage.uploads_dir.iterdir()) == []


def test_duration_limit_enforced_and_cleaned_up(tmp_path: Path) -> None:
    """Videos exceeding SMART_SHED_MAX_DURATION_SECONDS must fail and clean up."""
    source = _create_synthetic_video(
        tmp_path / "too_long.mp4", width=160, height=120, fps=10.0, frame_count=30
    )  # 3.0 seconds
    settings = _make_settings(tmp_path / "storage", SMART_SHED_MAX_DURATION_SECONDS=2)
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)

    with open(source, "rb") as stream:
        with pytest.raises(VideoDurationExceededError):
            ingest_uploaded_video(
                stream,
                original_filename="too_long.mp4",
                storage=storage,
                settings=settings,
            )

    assert list(storage.uploads_dir.iterdir()) == []
    assert list(storage.metadata_dir.iterdir()) == []


@pytest.mark.parametrize(
    "bad_id",
    [
        "",
        "../secret",
        "..\\secret",
        "/etc/passwd",
        "not-a-uuid",
        "123e4567-e89b-12d3-a456-426614174000/../../evil",
        "123e4567-e89b-12d3-a456-426614174000\x00",
        " 123e4567-e89b-12d3-a456-426614174000 ",
    ],
)
def test_path_traversal_video_ids_rejected(tmp_path: Path, bad_id: str) -> None:
    """Invalid or traversal video IDs must raise InvalidVideoIdError."""
    storage = LocalVideoStorage(tmp_path / "storage")

    with pytest.raises(InvalidVideoIdError):
        validate_video_id(bad_id)

    with pytest.raises(InvalidVideoIdError):
        storage.build_upload_path(bad_id, ".mp4")

    with pytest.raises(InvalidVideoIdError):
        storage.build_metadata_path(bad_id)

    with pytest.raises(InvalidVideoIdError):
        storage.build_output_dir(bad_id)


def test_malicious_original_filename_never_used_as_path(tmp_path: Path) -> None:
    """Uploaded traversal filename must be sanitized and stored strictly by UUID."""
    source = _create_synthetic_video(tmp_path / "safe.mp4", frame_count=5, fps=5.0)
    settings = _make_settings(tmp_path / "storage")
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)

    assert sanitize_original_filename("../../etc/passwd.mp4") == "passwd.mp4"
    assert sanitize_original_filename(r"C:\Windows\System32\evil.avi") == "evil.avi"

    with open(source, "rb") as stream:
        meta = ingest_uploaded_video(
            stream,
            original_filename="../../outside/escape.mp4",
            storage=storage,
            settings=settings,
        )

    assert meta.original_filename == "escape.mp4"
    stored_path = storage.uploads_dir / meta.stored_filename
    assert stored_path.is_file()
    assert stored_path.resolve().is_relative_to(storage.uploads_dir.resolve())


def test_invalid_metadata_not_fabricated(tmp_path: Path) -> None:
    """OpenCV reporting 0/NaN FPS, frame count, or dimensions must raise cleanly."""
    dummy_file = tmp_path / "fake.mp4"
    dummy_file.write_bytes(b"placeholder")

    class FakeBadCapture:
        def __init__(self, props: dict[int, float]) -> None:
            self._props = props
            self.released = False

        def isOpened(self) -> bool:
            return True

        def get(self, prop: int) -> float:
            return self._props.get(prop, 0.0)

        def read(self) -> tuple[bool, Any]:
            return True, np.zeros((10, 10, 3), dtype=np.uint8)

        def release(self) -> None:
            self.released = True

    invalid_cases = [
        {cv2.CAP_PROP_FPS: 0.0, cv2.CAP_PROP_FRAME_COUNT: 10.0, cv2.CAP_PROP_FRAME_WIDTH: 160.0, cv2.CAP_PROP_FRAME_HEIGHT: 120.0},
        {cv2.CAP_PROP_FPS: float("nan"), cv2.CAP_PROP_FRAME_COUNT: 10.0, cv2.CAP_PROP_FRAME_WIDTH: 160.0, cv2.CAP_PROP_FRAME_HEIGHT: 120.0},
        {cv2.CAP_PROP_FPS: 10.0, cv2.CAP_PROP_FRAME_COUNT: 0.0, cv2.CAP_PROP_FRAME_WIDTH: 160.0, cv2.CAP_PROP_FRAME_HEIGHT: 120.0},
        {cv2.CAP_PROP_FPS: 10.0, cv2.CAP_PROP_FRAME_COUNT: 10.0, cv2.CAP_PROP_FRAME_WIDTH: 0.0, cv2.CAP_PROP_FRAME_HEIGHT: 120.0},
    ]

    for props in invalid_cases:
        cap = FakeBadCapture(props)
        with patch("cv2.VideoCapture", return_value=cap):
            with pytest.raises(InvalidVideoMetadataError):
                inspect_video(dummy_file)
        assert cap.released is True


def test_frame_iterator_stride_timestamps_and_max_frames(tmp_path: Path) -> None:
    """Frame iterator must respect frame_stride, timestamps, max_frames, and decode order."""
    source = _create_synthetic_video(
        tmp_path / "stride.mp4", width=160, height=120, fps=10.0, frame_count=12
    )

    with VideoFrameReader(source, frame_stride=3) as reader:
        frames = list(reader.iter_frames())

    assert [f.frame_index for f in frames] == [0, 3, 6, 9]
    assert [f.timestamp_seconds for f in frames] == pytest.approx([0.0, 0.3, 0.6, 0.9], abs=0.01)
    assert all(f.frame.shape == (120, 160, 3) for f in frames)
    # Moving rectangle ensures sampled frames are actually distinct.
    assert not np.array_equal(frames[0].frame, frames[1].frame)

    limited = list(iter_video_frames(source, frame_stride=2, max_frames=3))
    assert [f.frame_index for f in limited] == [0, 2, 4]


def test_frame_iterator_handles_decode_failure_and_releases_handle(tmp_path: Path) -> None:
    """Verify graceful skip/error on bad frames and guaranteed VideoCapture.release()."""
    dummy = tmp_path / "stream.mp4"
    dummy.write_bytes(b"placeholder")

    class FakeCapture:
        def __init__(self, fail_on_index: int | None = None, total: int = 4) -> None:
            self.fail_on_index = fail_on_index
            self.total = total
            self.cursor = -1
            self.released = False

        def isOpened(self) -> bool:
            return True

        def get(self, prop: int) -> float:
            if prop == cv2.CAP_PROP_FPS:
                return 10.0
            if prop == cv2.CAP_PROP_FRAME_COUNT:
                return float(self.total)
            return 0.0

        def grab(self) -> bool:
            self.cursor += 1
            return self.cursor < self.total

        def retrieve(self) -> tuple[bool, Any]:
            if self.cursor == self.fail_on_index:
                return False, None
            return True, np.full((16, 16, 3), self.cursor, dtype=np.uint8)

        def release(self) -> None:
            self.released = True

    # Strict mode raises on decode failure and still releases handle
    strict_cap = FakeCapture(fail_on_index=1, total=4)
    with patch("cv2.VideoCapture", return_value=strict_cap):
        with pytest.raises(CorruptedVideoError, match="frame 1"):
            list(iter_video_frames(dummy, skip_unreadable_frames=False))
    assert strict_cap.released is True

    # Lenient mode skips bad frame and continues cleanly
    skip_cap = FakeCapture(fail_on_index=1, total=4)
    with patch("cv2.VideoCapture", return_value=skip_cap):
        frames = list(iter_video_frames(dummy, skip_unreadable_frames=True))
    assert [f.frame_index for f in frames] == [0, 2, 3]
    assert skip_cap.released is True

    # Early break inside context manager also releases handle immediately
    early_cap = FakeCapture(fail_on_index=None, total=10)
    with patch("cv2.VideoCapture", return_value=early_cap):
        with VideoFrameReader(dummy, frame_stride=1) as reader:
            first = next(reader.iter_frames())
            assert first.frame_index == 0
    assert early_cap.released is True


def test_load_missing_metadata_raises_storage_error(tmp_path: Path) -> None:
    """Loading metadata for an unknown valid UUID should raise StorageError."""
    storage = LocalVideoStorage(tmp_path / "storage")
    with pytest.raises(StorageError, match="not found"):
        storage.load_metadata("123e4567-e89b-12d3-a456-426614174000")
