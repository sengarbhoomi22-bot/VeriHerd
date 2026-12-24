"""Normalized feeding and water zone configuration and overlap utilities."""

from __future__ import annotations

import json
from typing import Sequence

from pydantic import ValidationError

from app.schemas.smart_shed import NormalizedZone, ZoneType
from app.services.smart_shed.exceptions import InvalidZoneConfigError


def validate_zones(
    zones: Sequence[NormalizedZone],
    *,
    expected_type: ZoneType | None = None,
) -> list[NormalizedZone]:
    """Validate normalized zone geometry, uniqueness, and optional expected type."""
    seen_ids: set[str] = set()
    validated: list[NormalizedZone] = []

    for zone in zones:
        if expected_type is not None and zone.zone_type != expected_type:
            raise InvalidZoneConfigError(
                f"Zone {zone.zone_id!r} has type {zone.zone_type!r}, expected {expected_type!r}."
            )
        if zone.x2 <= zone.x1 or zone.y2 <= zone.y1:
            raise InvalidZoneConfigError(
                f"Zone {zone.zone_id!r} must satisfy x2 > x1 and y2 > y1 "
                f"(got x1={zone.x1}, y1={zone.y1}, x2={zone.x2}, y2={zone.y2})."
            )
        if zone.zone_id in seen_ids:
            raise InvalidZoneConfigError(f"Duplicate zone_id detected: {zone.zone_id!r}.")
        seen_ids.add(zone.zone_id)
        validated.append(zone)

    return validated


def parse_zones_json(
    raw_json: str | None,
    *,
    expected_type: ZoneType,
) -> list[NormalizedZone]:
    """Parse and validate a JSON array of normalized zones from configuration."""
    if raw_json is None or not raw_json.strip():
        return []
    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise InvalidZoneConfigError(
            f"Invalid JSON for {expected_type} zones: {exc}"
        ) from exc

    if not isinstance(parsed, list):
        raise InvalidZoneConfigError(
            f"{expected_type.title()} zones configuration must be a JSON list."
        )

    zones: list[NormalizedZone] = []
    for idx, item in enumerate(parsed):
        if not isinstance(item, dict):
            raise InvalidZoneConfigError(
                f"{expected_type.title()} zone entry at index {idx} must be an object."
            )
        data = dict(item)
        data.setdefault("zone_type", expected_type)
        try:
            zones.append(NormalizedZone.model_validate(data))
        except ValidationError as exc:
            raise InvalidZoneConfigError(
                f"Invalid {expected_type} zone at index {idx}: {exc}"
            ) from exc

    return validate_zones(zones, expected_type=expected_type)


def compute_zone_overlap(
    box_norm: tuple[float, float, float, float],
    zone: NormalizedZone,
) -> float:
    """Return fraction of the animal bounding box overlapping `zone` (`0.0..1.0`)."""
    bx1, by1, bx2, by2 = box_norm
    inter_x1 = max(bx1, zone.x1)
    inter_y1 = max(by1, zone.y1)
    inter_x2 = min(bx2, zone.x2)
    inter_y2 = min(by2, zone.y2)

    if inter_x2 <= inter_x1 or inter_y2 <= inter_y1:
        return 0.0

    inter_area = (inter_x2 - inter_x1) * (inter_y2 - inter_y1)
    box_area = max((bx2 - bx1) * (by2 - by1), 1e-9)
    return min(1.0, max(0.0, inter_area / box_area))


def find_best_zone_match(
    box_norm: tuple[float, float, float, float],
    zones: Sequence[NormalizedZone],
    *,
    min_overlap: float = 0.05,
    camera_id: str | None = None,
) -> tuple[str | None, float]:
    """Find the strongest overlapping zone matching optional `camera_id`."""
    best_id: str | None = None
    best_overlap = 0.0

    for zone in zones:
        if zone.camera_id is not None and camera_id is not None and zone.camera_id != camera_id:
            continue
        overlap = compute_zone_overlap(box_norm, zone)
        if overlap >= min_overlap and overlap > best_overlap:
            best_id = zone.zone_id
            best_overlap = overlap

    return best_id, round(best_overlap, 4)
