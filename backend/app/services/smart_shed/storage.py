"""Safe local filesystem storage for Smart Shed videos and metadata.

Design guarantees:
- Only server-generated UUID4 identifiers are used in filesystem paths.
- Untrusted original filenames are sanitized for display only and never joined
  into storage paths.
- Separate subdirectories isolate raw uploads, JSON metadata, and future
  processing outputs under `SMART_SHED_STORAGE_DIR`.
- Upload size limits are enforced incrementally while streaming.
- Partial/temporary files are cleaned up on any write or validation error.
- Metadata JSON writes are atomic (temp file + fsync + `os.replace`).
"""

from __future__ import annotations

import logging
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import tempfile
from typing import BinaryIO
from uuid import UUID, uuid4

from pydantic import ValidationError

from app.schemas.smart_shed import SmartShedVideoMetadata
from app.services.smart_shed.exceptions import (
    CorruptedVideoError,
    InvalidVideoIdError,
    StorageError,
    UploadTooLargeError,
)

logger = logging.getLogger(__name__)

_DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1 MiB
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_EXTENSION_RE = re.compile(r"^\.[a-z0-9]{1,10}$")


def generate_video_id() -> str:
    """Generate a new canonical UUID4 string for an uploaded video."""
    return str(uuid4())


def validate_video_id(video_id: str) -> str:
    """Validate that `video_id` is a canonical UUID string with no path characters.

    Raises:
        InvalidVideoIdError: If the identifier is empty, contains traversal or
            separator characters, or is not a valid canonical UUID.
    """
    if not isinstance(video_id, str) or not video_id:
        raise InvalidVideoIdError("Video ID must be a non-empty UUID string.")

    if (
        "/" in video_id
        or "\\" in video_id
        or ".." in video_id
        or "\x00" in video_id
        or video_id.strip() != video_id
    ):
        raise InvalidVideoIdError(f"Invalid video ID format: {video_id!r}")

    try:
        parsed = UUID(video_id)
    except ValueError as exc:
        raise InvalidVideoIdError(f"Video ID is not a valid UUID: {video_id!r}") from exc

    canonical = str(parsed)
    if video_id.lower() != canonical:
        raise InvalidVideoIdError(
            f"Video ID must be in canonical hyphenated UUID format: {video_id!r}"
        )
    return canonical


def sanitize_original_filename(filename: str | None) -> str:
    """Return a safe display-only basename stripped of directories and control chars.

    The returned string must never be used directly as a filesystem path.
    """
    if not filename:
        return "unnamed_video"

    # Strip both Windows and POSIX path segments regardless of host OS.
    basename = PureWindowsPath(filename).name
    basename = PurePosixPath(basename).name
    basename = _CONTROL_CHARS_RE.sub("", basename).strip()
    if basename in {"", ".", ".."}:
        return "unnamed_video"
    return basename[:255]


class LocalVideoStorage:
    """Manages safe local directories, streamed uploads, and atomic metadata files."""

    def __init__(self, base_dir: Path | str) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.uploads_dir = (self.base_dir / "uploads").resolve()
        self.metadata_dir = (self.base_dir / "metadata").resolve()
        self.outputs_dir = (self.base_dir / "outputs").resolve()
        self.jobs_dir = (self.base_dir / "jobs").resolve()
        self.ensure_directories()

    def ensure_directories(self) -> None:
        """Create required storage subdirectories if they do not exist."""
        try:
            for directory in (
                self.uploads_dir,
                self.metadata_dir,
                self.outputs_dir,
                self.jobs_dir,
            ):
                directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(
                f"Failed to initialize Smart Shed storage under {self.base_dir}: {exc}"
            ) from exc

    def _resolve_within(self, root: Path, filename: str) -> Path:
        """Resolve a child path inside `root` and reject any escape attempt."""
        resolved_root = root.resolve()
        candidate = (resolved_root / filename).resolve()
        if not candidate.is_relative_to(resolved_root) or candidate == resolved_root:
            raise InvalidVideoIdError(
                f"Resolved path escapes allowed storage directory: {filename!r}"
            )
        return candidate

    def build_upload_path(self, video_id: str, extension: str) -> Path:
        """Return the safe path for an uploaded video file."""
        safe_id = validate_video_id(video_id)
        normalized_ext = extension.lower().strip()
        if not _EXTENSION_RE.match(normalized_ext):
            raise StorageError(f"Unsafe file extension for storage: {extension!r}")
        return self._resolve_within(self.uploads_dir, f"{safe_id}{normalized_ext}")

    def build_metadata_path(self, video_id: str) -> Path:
        """Return the safe path for a video's JSON metadata record."""
        safe_id = validate_video_id(video_id)
        return self._resolve_within(self.metadata_dir, f"{safe_id}.json")

    def build_output_dir(self, video_id: str) -> Path:
        """Return the safe per-video/job output directory path."""
        safe_id = validate_video_id(video_id)
        return self._resolve_within(self.outputs_dir, safe_id)

    def build_job_path(self, job_id: str) -> Path:
        """Return the safe path for a processing job's JSON state file."""
        safe_id = validate_video_id(job_id)
        return self._resolve_within(self.jobs_dir, f"{safe_id}.json")

    def to_relative_path(self, path: Path) -> str:
        """Return a safe POSIX-style path relative to `base_dir` (never absolute)."""
        resolved = path.resolve()
        if not resolved.is_relative_to(self.base_dir):
            raise StorageError(f"Path is outside storage directory: {path.name!r}")
        return resolved.relative_to(self.base_dir).as_posix()

    def resolve_upload_path(self, metadata: SmartShedVideoMetadata) -> Path:
        """Safely resolve the raw uploaded video path for validated metadata."""
        ext = Path(metadata.stored_filename).suffix.lower()
        return self.build_upload_path(metadata.video_id, ext)

    def write_json_atomic(self, target_path: Path, json_payload: str) -> Path:
        """Atomically persist a JSON string inside `base_dir`."""
        resolved_target = target_path.resolve()
        if not resolved_target.is_relative_to(self.base_dir):
            raise StorageError("Refused atomic JSON write outside storage directory.")
        resolved_target.parent.mkdir(parents=True, exist_ok=True)

        temp_path: Path | None = None
        try:
            fd, raw_tmp = tempfile.mkstemp(
                prefix=f"{resolved_target.stem}.",
                suffix=".tmp",
                dir=str(resolved_target.parent),
            )
            temp_path = Path(raw_tmp)
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                tmp_file.write(json_payload)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(temp_path, resolved_target)
            temp_path = None
        except OSError as exc:
            if temp_path is not None:
                self.cleanup_file(temp_path)
            raise StorageError(
                f"Failed to persist JSON file {resolved_target.name}: {exc}"
            ) from exc
        return resolved_target

    def save_upload_stream(
        self,
        stream: BinaryIO,
        extension: str,
        *,
        max_bytes: int,
        video_id: str | None = None,
        chunk_size: int = _DEFAULT_CHUNK_SIZE,
    ) -> tuple[str, Path, int]:
        """Stream a binary upload to disk while enforcing `max_bytes`.

        Args:
            stream: Readable binary file-like object.
            extension: Already-validated lowercase file extension (with leading dot).
            max_bytes: Strict maximum permitted upload size in bytes.
            video_id: Optional pre-generated UUID; generated if omitted.
            chunk_size: Stream read chunk size in bytes.

        Returns:
            Tuple of `(video_id, stored_path, total_bytes_written)`.

        Raises:
            UploadTooLargeError: If stream exceeds `max_bytes` (partial file deleted).
            CorruptedVideoError: If stream contains zero bytes (partial file deleted).
            StorageError: On filesystem write failure (partial file deleted).
        """
        if max_bytes < 1:
            raise ValueError("max_bytes must be at least 1.")
        if chunk_size < 1:
            raise ValueError("chunk_size must be at least 1.")

        self.ensure_directories()
        resolved_id = validate_video_id(video_id) if video_id is not None else generate_video_id()
        target_path = self.build_upload_path(resolved_id, extension)

        total_bytes = 0
        try:
            with open(target_path, "wb") as dst:
                while True:
                    # Read at most `chunk_size` bytes so oversized files are never
                    # loaded into memory all at once.
                    remaining = max_bytes - total_bytes
                    read_size = min(chunk_size, remaining + 1)
                    chunk = stream.read(read_size)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise UploadTooLargeError(
                            f"Uploaded video exceeds maximum allowed size of {max_bytes} bytes."
                        )
                    dst.write(chunk)
        except UploadTooLargeError:
            self.cleanup_file(target_path)
            raise
        except OSError as exc:
            self.cleanup_file(target_path)
            raise StorageError(f"Failed to save uploaded video stream: {exc}") from exc

        if total_bytes == 0:
            self.cleanup_file(target_path)
            raise CorruptedVideoError("Uploaded video file is empty (0 bytes).")

        return resolved_id, target_path, total_bytes

    def save_metadata(self, metadata: SmartShedVideoMetadata) -> Path:
        """Persist video metadata JSON atomically inside `metadata_dir`."""
        self.ensure_directories()
        target_path = self.build_metadata_path(metadata.video_id)
        payload = metadata.model_dump_json(indent=2)

        temp_path: Path | None = None
        try:
            fd, raw_tmp = tempfile.mkstemp(
                prefix=f"{metadata.video_id}.",
                suffix=".tmp",
                dir=str(self.metadata_dir),
            )
            temp_path = Path(raw_tmp)
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                tmp_file.write(payload)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(temp_path, target_path)
            temp_path = None
        except OSError as exc:
            if temp_path is not None:
                self.cleanup_file(temp_path)
            raise StorageError(
                f"Failed to persist metadata for video {metadata.video_id}: {exc}"
            ) from exc

        return target_path

    def load_metadata(self, video_id: str) -> SmartShedVideoMetadata:
        """Load and validate persisted metadata for a given canonical video ID."""
        metadata_path = self.build_metadata_path(video_id)
        if not metadata_path.is_file():
            raise StorageError(f"Metadata not found for video ID {video_id}.")
        try:
            raw_json = metadata_path.read_text(encoding="utf-8")
            return SmartShedVideoMetadata.model_validate_json(raw_json)
        except (OSError, ValidationError) as exc:
            raise StorageError(
                f"Failed to read metadata for video ID {video_id}: {exc}"
            ) from exc

    def cleanup_file(self, path: Path | None) -> None:
        """Best-effort deletion of a file confined within `base_dir`."""
        if path is None:
            return
        try:
            resolved = path.resolve()
            if not resolved.is_relative_to(self.base_dir):
                logger.warning("Refused cleanup outside storage dir: %s", resolved)
                return
            if resolved.is_file():
                resolved.unlink()
        except OSError as exc:
            logger.warning("Failed to remove temporary file %s: %s", path, exc)
