"""Deterministic, overlap-safe aggregation of behaviour observations for welfare evaluation."""

from __future__ import annotations

import math
from typing import Any, Sequence

from app.schemas.smart_shed import BehaviorLabel, BehaviorObservation, ClassificationMethod
from app.schemas.smart_shed_welfare import (
    BehaviorAggregate,
    ObservationWindow,
    WelfareAssessmentConfig,
    WelfareFeatureSummary,
)
from app.services.smart_shed.behavior_timeline import ALL_BEHAVIORS


def _is_valid_observation(obs: Any) -> bool:
    """Reject missing, non-numeric, negative, or non-finite timestamps/confidences."""
    ts = getattr(obs, "timestamp_seconds", None)
    conf = getattr(obs, "confidence", None)
    tid = getattr(obs, "track_id", None)
    if tid is None or ts is None or conf is None:
        return False
    try:
        ts_f = float(ts)
        conf_f = float(conf)
        tid_i = int(tid)
    except (TypeError, ValueError):
        return False
    if tid_i < 0 or not math.isfinite(ts_f) or ts_f < 0.0:
        return False
    if not math.isfinite(conf_f) or conf_f < 0.0 or conf_f > 1.0:
        return False
    return True


def _pick_better_observation(
    existing: BehaviorObservation,
    candidate: BehaviorObservation,
) -> BehaviorObservation:
    """Resolve duplicate timestamps deterministically (prefer model > reliable > higher conf)."""
    def _rank(o: BehaviorObservation) -> tuple[int, int, int, float]:
        is_not_held = 0 if bool(getattr(o, "smoothed_held", False)) else 1
        is_model = 1 if o.classification_method == "model" else 0
        is_known = 1 if o.behavior != "UNKNOWN" else 0
        return (is_not_held, is_model, is_known, o.confidence)

    return candidate if _rank(candidate) > _rank(existing) else existing


def aggregate_welfare_features(
    observations: Sequence[BehaviorObservation],
    *,
    track_id: int,
    config: WelfareAssessmentConfig,
    window_start_seconds: float | None = None,
    window_end_seconds: float | None = None,
) -> WelfareFeatureSummary:
    """Aggregate clean, non-overlapping welfare features for one temporary track ID.

    Safety guarantees:
    - Handles out-of-order observations via deterministic sorting.
    - Deduplicates identical `(track_id, timestamp_seconds)` entries safely.
    - Collapses overlapping timestamps so durations are NEVER double-counted.
    - Stops accumulating duration across gaps `> max_gap_seconds` so missing
      observations are never mistaken for inactivity.
    - Skips invalid/missing timestamps explicitly instead of inventing values.
    """
    invalid_skipped = 0
    filtered: list[BehaviorObservation] = []

    for obs in observations:
        if not _is_valid_observation(obs):
            invalid_skipped += 1
            continue
        if obs.track_id != track_id:
            continue
        if window_start_seconds is not None and obs.timestamp_seconds < window_start_seconds:
            continue
        if window_end_seconds is not None and obs.timestamp_seconds > window_end_seconds:
            continue
        filtered.append(obs)

    # Sort deterministically by timestamp then frame number
    filtered.sort(key=lambda o: (o.timestamp_seconds, o.frame_number))

    # Deduplicate same timestamp entries (never double-count overlapping observations)
    dedup_map: dict[float, BehaviorObservation] = {}
    duplicates_removed = 0
    overlapping_collapsed = 0

    for obs in filtered:
        ts_key = round(float(obs.timestamp_seconds), 4)
        if ts_key in dedup_map:
            duplicates_removed += 1
            overlapping_collapsed += 1
            dedup_map[ts_key] = _pick_better_observation(dedup_map[ts_key], obs)
        else:
            dedup_map[ts_key] = obs

    clean_obs = [dedup_map[k] for k in sorted(dedup_map.keys())]

    if not clean_obs:
        empty_breakdown = {
            b: BehaviorAggregate(
                behavior=b,
                duration_seconds=0.0,
                percent_of_observed_time=0.0,
                observation_count=0,
                reliable_observation_count=0,
                alert_reliable_observation_count=0,
                average_confidence=None,
                longest_bout_seconds=0.0,
                bout_count=0,
            )
            for b in ALL_BEHAVIORS
        }
        return WelfareFeatureSummary(
            track_id=track_id,
            window=ObservationWindow(
                requested_start_seconds=window_start_seconds,
                requested_end_seconds=window_end_seconds,
            ),
            total_observed_duration_seconds=0.0,
            known_behavior_duration_seconds=0.0,
            unknown_duration_seconds=0.0,
            known_behavior_percent=0.0,
            unknown_observation_count=0,
            total_observations=0,
            reliable_observations=0,
            average_confidence=None,
            known_average_confidence=None,
            transition_count=0,
            distinct_observation_intervals=0,
            duplicate_observations_removed=duplicates_removed,
            invalid_observations_skipped=invalid_skipped,
            overlapping_intervals_collapsed=overlapping_collapsed,
            smoothed_held_observations=0,
            model_based_observations=0,
            heuristic_observations=0,
            classification_methods_used=[],
            by_behavior=empty_breakdown,
        )

    # Track per-behaviour metrics
    dur_by_b: dict[BehaviorLabel, float] = {b: 0.0 for b in ALL_BEHAVIORS}
    count_by_b: dict[BehaviorLabel, int] = {b: 0 for b in ALL_BEHAVIORS}
    reliable_by_b: dict[BehaviorLabel, int] = {b: 0 for b in ALL_BEHAVIORS}
    alert_reliable_by_b: dict[BehaviorLabel, int] = {b: 0 for b in ALL_BEHAVIORS}
    conf_sum_by_b: dict[BehaviorLabel, float] = {b: 0.0 for b in ALL_BEHAVIORS}
    bout_count_by_b: dict[BehaviorLabel, int] = {b: 0 for b in ALL_BEHAVIORS}
    longest_bout_by_b: dict[BehaviorLabel, float] = {b: 0.0 for b in ALL_BEHAVIORS}

    def _welfare_label(o: BehaviorObservation) -> BehaviorLabel:
        """Never let a temporally held smoothed label count as confirmed welfare evidence."""
        return "UNKNOWN" if bool(getattr(o, "smoothed_held", False)) else o.behavior

    methods_used: set[ClassificationMethod] = set()
    model_obs_count = 0
    heuristic_obs_count = 0
    smoothed_held_count = 0
    total_conf_sum = 0.0
    known_conf_sum = 0.0
    known_obs_count = 0
    reliable_obs_count = 0
    transition_count = 0
    distinct_intervals = 1

    active_bout_label: BehaviorLabel = _welfare_label(clean_obs[0])
    active_bout_duration = 0.0
    bout_count_by_b[active_bout_label] += 1

    for idx, obs in enumerate(clean_obs):
        is_held = bool(getattr(obs, "smoothed_held", False))
        if is_held:
            smoothed_held_count += 1
        # Held frames preserve display continuity in BehaviorTimeline/overlay,
        # but count strictly as UNKNOWN for welfare evidence, durations, bouts,
        # known percentage, confidence, and alert eligibility.
        b: BehaviorLabel = _welfare_label(obs)
        count_by_b[b] += 1
        conf_sum_by_b[b] += obs.confidence
        total_conf_sum += obs.confidence
        methods_used.add(obs.classification_method)

        if obs.classification_method == "model":
            model_obs_count += 1
        else:
            heuristic_obs_count += 1

        is_known = b != "UNKNOWN"
        is_reliable = (
            is_known
            and obs.confidence >= config.min_average_confidence
            and obs.evidence_quality != "insufficient"
        )
        is_alert_reliable = (
            is_reliable
            and obs.confidence >= config.alert_min_confidence
        )
        if is_known:
            known_obs_count += 1
            known_conf_sum += obs.confidence
        if is_reliable:
            reliable_obs_count += 1
            reliable_by_b[b] += 1
        if is_alert_reliable:
            alert_reliable_by_b[b] += 1

        if idx == 0:
            continue

        prev = clean_obs[idx - 1]
        prev_b = _welfare_label(prev)
        dt = obs.timestamp_seconds - prev.timestamp_seconds
        if dt <= 0.0:
            overlapping_collapsed += 1
            continue

        if dt > config.max_gap_seconds:
            # Close previous interval & bout cleanly; missing time is NEVER counted.
            longest_bout_by_b[active_bout_label] = max(
                longest_bout_by_b[active_bout_label], active_bout_duration
            )
            distinct_intervals += 1
            active_bout_label = b
            active_bout_duration = 0.0
            bout_count_by_b[b] += 1
            continue

        # Attribute elapsed interval strictly to the outgoing welfare-eligible state
        dur_by_b[prev_b] += dt

        if b == active_bout_label:
            active_bout_duration += dt
        else:
            if prev_b == active_bout_label:
                active_bout_duration += dt
            longest_bout_by_b[active_bout_label] = max(
                longest_bout_by_b[active_bout_label], active_bout_duration
            )
            if prev_b != "UNKNOWN" and b != "UNKNOWN":
                transition_count += 1
            active_bout_label = b
            active_bout_duration = 0.0
            bout_count_by_b[b] += 1

    # Flush final open bout
    longest_bout_by_b[active_bout_label] = max(
        longest_bout_by_b[active_bout_label], active_bout_duration
    )

    total_duration = sum(dur_by_b.values())
    unknown_duration = dur_by_b["UNKNOWN"]
    known_duration = max(0.0, total_duration - unknown_duration)
    known_pct = (
        round((known_duration / total_duration) * 100.0, 2)
        if total_duration > 0.0
        else 0.0
    )

    by_behavior: dict[BehaviorLabel, BehaviorAggregate] = {}
    for b in ALL_BEHAVIORS:
        cnt = count_by_b[b]
        dur = dur_by_b[b]
        pct = round((dur / total_duration) * 100.0, 2) if total_duration > 0.0 else 0.0
        by_behavior[b] = BehaviorAggregate(
            behavior=b,
            duration_seconds=round(dur, 4),
            percent_of_observed_time=pct,
            observation_count=cnt,
            reliable_observation_count=reliable_by_b[b],
            alert_reliable_observation_count=alert_reliable_by_b[b],
            average_confidence=round(conf_sum_by_b[b] / cnt, 4) if cnt > 0 else None,
            longest_bout_seconds=round(longest_bout_by_b[b], 4),
            bout_count=bout_count_by_b[b],
        )

    first_ts = clean_obs[0].timestamp_seconds
    last_ts = clean_obs[-1].timestamp_seconds

    return WelfareFeatureSummary(
        track_id=track_id,
        window=ObservationWindow(
            requested_start_seconds=window_start_seconds,
            requested_end_seconds=window_end_seconds,
            actual_first_timestamp_seconds=round(first_ts, 4),
            actual_last_timestamp_seconds=round(last_ts, 4),
            span_seconds=round(max(0.0, last_ts - first_ts), 4),
        ),
        total_observed_duration_seconds=round(total_duration, 4),
        known_behavior_duration_seconds=round(known_duration, 4),
        unknown_duration_seconds=round(unknown_duration, 4),
        known_behavior_percent=known_pct,
        unknown_observation_count=count_by_b["UNKNOWN"],
        total_observations=len(clean_obs),
        reliable_observations=reliable_obs_count,
        average_confidence=round(total_conf_sum / len(clean_obs), 4),
        known_average_confidence=(
            round(known_conf_sum / known_obs_count, 4) if known_obs_count > 0 else None
        ),
        transition_count=transition_count,
        distinct_observation_intervals=distinct_intervals,
        duplicate_observations_removed=duplicates_removed,
        invalid_observations_skipped=invalid_skipped,
        overlapping_intervals_collapsed=overlapping_collapsed,
        smoothed_held_observations=smoothed_held_count,
        model_based_observations=model_obs_count,
        heuristic_observations=heuristic_obs_count,
        classification_methods_used=sorted(methods_used),
        by_behavior=by_behavior,
    )
