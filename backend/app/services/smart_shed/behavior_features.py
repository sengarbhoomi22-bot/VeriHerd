"""Normalized motion, geometry, and zone-interaction feature extraction per track ID."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from typing import Sequence

from app.schemas.smart_shed import AnimalDetection, MotionFeatures, NormalizedZone
from app.services.smart_shed.behavior_zones import find_best_zone_match


@dataclass(slots=True)
class _TrackHistoryEntry:
    frame_number: int
    timestamp_seconds: float
    cx: float
    cy: float
    w: float
    h: float
    area: float
    aspect_ratio: float


class MotionFeatureExtractor:
    """Maintains bounded per-track history to compute resolution/FPS-normalized features.

    Key design properties:
    - All positions and displacements are normalized by frame dimensions (`0..1`),
      and speeds are divided by actual elapsed video time (`dt` seconds), handling
      variable FPS, frame stride, and missed detections cleanly.
    - When a track disappears longer than `max_gap_seconds`, continuous visibility
      resets and step speed is suppressed to prevent occlusion teleportation spikes.
    - Call `reset()` between every video-processing job to prevent state leakage.
    """

    def __init__(
        self,
        *,
        window_size: int = 8,
        max_gap_seconds: float = 2.0,
        feeding_zones: Sequence[NormalizedZone] = (),
        water_zones: Sequence[NormalizedZone] = (),
        camera_id: str | None = None,
    ) -> None:
        if window_size < 2:
            raise ValueError("window_size must be at least 2.")
        self.window_size = window_size
        self.max_gap_seconds = max_gap_seconds
        self.feeding_zones = list(feeding_zones)
        self.water_zones = list(water_zones)
        self.camera_id = camera_id
        self._histories: dict[int, deque[_TrackHistoryEntry]] = {}
        self._visibility_start: dict[int, float] = {}

    def reset(self) -> None:
        """Clear all per-track motion history between jobs."""
        self._histories.clear()
        self._visibility_start.clear()

    def extract(
        self,
        detection: AnimalDetection,
        *,
        frame_width: int,
        frame_height: int,
    ) -> MotionFeatures:
        """Update bounded track history and compute normalized `MotionFeatures`."""
        if detection.track_id is None:
            raise ValueError("MotionFeatureExtractor requires a non-null temporary track_id.")
        if frame_width <= 0 or frame_height <= 0:
            raise ValueError("frame_width and frame_height must be positive integers.")

        tid = detection.track_id
        x1 = max(0.0, min(1.0, detection.bbox.x1 / frame_width))
        y1 = max(0.0, min(1.0, detection.bbox.y1 / frame_height))
        x2 = max(x1, min(1.0, detection.bbox.x2 / frame_width))
        y2 = max(y1, min(1.0, detection.bbox.y2 / frame_height))

        w_norm = max(x2 - x1, 1e-6)
        h_norm = max(y2 - y1, 1e-6)
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        bottom_y_norm = y2
        area_norm = min(1.0, max(0.0, w_norm * h_norm))

        # Flag bounding boxes touching frame boundaries (truncated / partial visibility)
        edge_margin = 0.015
        edge_clipped = (
            x1 <= edge_margin
            or y1 <= edge_margin
            or x2 >= (1.0 - edge_margin)
            or y2 >= (1.0 - edge_margin)
        )

        # True pixel aspect ratio (width / height) preserves real body geometry
        # on wide barn cameras like 1112x354 instead of distorting by aspect ratio.
        px_w = max(detection.bbox.x2 - detection.bbox.x1, 1e-3)
        px_h = max(detection.bbox.y2 - detection.bbox.y1, 1e-3)
        aspect_ratio = px_w / px_h

        history = self._histories.get(tid)
        if history is None:
            history = deque(maxlen=self.window_size)
            self._histories[tid] = history
            self._visibility_start[tid] = detection.timestamp_seconds

        step_disp = 0.0
        step_speed: float | None = None
        window_disp = 0.0
        window_speed: float | None = None
        direction_deg: float | None = None
        area_change_rate: float | None = None
        ar_change_rate: float | None = None
        dt_prev: float | None = None

        if history:
            prev = history[-1]
            dt_prev = detection.timestamp_seconds - prev.timestamp_seconds
            if dt_prev > self.max_gap_seconds:
                # Track reappeared after a long occlusion gap: reset visibility & window.
                history.clear()
                self._visibility_start[tid] = detection.timestamp_seconds
            elif dt_prev > 0.0:
                dx = cx - prev.cx
                dy = cy - prev.cy
                step_disp = math.hypot(dx, dy)
                step_speed = step_disp / dt_prev
                if prev.area > 1e-6:
                    area_change_rate = ((area_norm - prev.area) / prev.area) / dt_prev
                ar_change_rate = (aspect_ratio - prev.aspect_ratio) / dt_prev

        entry = _TrackHistoryEntry(
            frame_number=detection.frame_number,
            timestamp_seconds=detection.timestamp_seconds,
            cx=cx,
            cy=cy,
            w=w_norm,
            h=h_norm,
            area=area_norm,
            aspect_ratio=aspect_ratio,
        )
        history.append(entry)

        if len(history) >= 2:
            oldest = history[0]
            dt_win = entry.timestamp_seconds - oldest.timestamp_seconds
            if dt_win > 0.0:
                wdx = entry.cx - oldest.cx
                wdy = entry.cy - oldest.cy
                window_disp = math.hypot(wdx, wdy)
                window_speed = window_disp / dt_win
                if window_disp > 1e-4:
                    # 0° = right, 90° = down (image coordinates)
                    angle = math.degrees(math.atan2(wdy, wdx))
                    direction_deg = round(angle % 360.0, 2)
                    if direction_deg >= 360.0:
                        direction_deg = 0.0

        vis_duration = max(
            0.0, detection.timestamp_seconds - self._visibility_start[tid]
        )

        feed_id, feed_overlap = find_best_zone_match(
            (x1, y1, x2, y2), self.feeding_zones, camera_id=self.camera_id
        )
        water_id, water_overlap = find_best_zone_match(
            (x1, y1, x2, y2), self.water_zones, camera_id=self.camera_id
        )

        return MotionFeatures(
            track_id=tid,
            frame_number=detection.frame_number,
            timestamp_seconds=round(detection.timestamp_seconds, 4),
            observation_count=len(history),
            center_x_norm=round(cx, 5),
            center_y_norm=round(cy, 5),
            width_norm=round(w_norm, 5),
            height_norm=round(h_norm, 5),
            aspect_ratio=round(aspect_ratio, 4),
            area_norm=round(area_norm, 5),
            step_displacement_norm=round(step_disp, 5),
            speed_norm_per_sec=round(step_speed, 5) if step_speed is not None else None,
            window_displacement_norm=round(window_disp, 5),
            window_speed_norm_per_sec=(
                round(window_speed, 5) if window_speed is not None else None
            ),
            direction_degrees=direction_deg,
            relative_area_change_rate=(
                round(area_change_rate, 4) if area_change_rate is not None else None
            ),
            bottom_y_norm=round(bottom_y_norm, 5),
            edge_clipped=edge_clipped,
            aspect_ratio_change_rate=(
                round(ar_change_rate, 4) if ar_change_rate is not None else None
            ),
            continuous_visibility_seconds=round(vis_duration, 4),
            time_since_prev_obs_seconds=(
                round(dt_prev, 4) if dt_prev is not None and dt_prev >= 0 else None
            ),
            feeding_zone_id=feed_id,
            feeding_zone_overlap=feed_overlap,
            water_zone_id=water_id,
            water_zone_overlap=water_overlap,
        )
