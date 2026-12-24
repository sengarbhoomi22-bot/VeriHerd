"""Behaviour timeline and video-level activity analytics builders."""

from __future__ import annotations

from collections import defaultdict
from typing import Mapping, Sequence

from app.schemas.smart_shed import (
    AnimalBehaviorTimeline,
    BehaviorLabel,
    BehaviorObservation,
    BehaviorSegment,
    BehaviorTransition,
    ClassificationMethod,
    VideoBehaviorAnalytics,
)

ALL_BEHAVIORS: tuple[BehaviorLabel, ...] = (
    "STANDING",
    "LYING",
    "WALKING",
    "FEEDING",
    "DRINKING",
    "INACTIVE",
    "UNKNOWN",
)


def build_behavior_timelines_and_analytics(
    *,
    job_id: str,
    video_id: str,
    video_duration_seconds: float,
    processing_duration_seconds: float,
    segments_by_track: Mapping[int, Sequence[BehaviorSegment]],
    transitions_by_track: Mapping[int, Sequence[BehaviorTransition]],
    observations: Sequence[BehaviorObservation],
    limitations: Sequence[str] = (),
) -> tuple[list[AnimalBehaviorTimeline], VideoBehaviorAnalytics]:
    """Aggregate per-track timelines and video-level behaviour analytics.

    Distinguishes total observed animal-time (summed across simultaneous tracks)
    from wall-clock video duration and never double-counts overlapping windows.
    """
    obs_by_track: dict[int, list[BehaviorObservation]] = defaultdict(list)
    for obs in observations:
        obs_by_track[obs.track_id].append(obs)

    all_track_ids = sorted(
        set(segments_by_track.keys()) | set(obs_by_track.keys())
    )

    timelines: list[AnimalBehaviorTimeline] = []
    agg_duration: dict[BehaviorLabel, float] = {b: 0.0 for b in ALL_BEHAVIORS}
    total_transitions = 0
    methods_global: set[ClassificationMethod] = set()

    for tid in all_track_ids:
        segs = sorted(
            segments_by_track.get(tid, []), key=lambda s: s.start_time_seconds
        )
        trans = sorted(
            transitions_by_track.get(tid, []), key=lambda t: t.timestamp_seconds
        )
        track_obs = obs_by_track.get(tid, [])

        dur_by_behavior: dict[BehaviorLabel, float] = {b: 0.0 for b in ALL_BEHAVIORS}
        conf_sums: dict[BehaviorLabel, float] = {b: 0.0 for b in ALL_BEHAVIORS}
        conf_counts: dict[BehaviorLabel, int] = {b: 0 for b in ALL_BEHAVIORS}
        track_methods: set[ClassificationMethod] = set()

        for seg in segs:
            dur_by_behavior[seg.behavior] += seg.duration_seconds
            agg_duration[seg.behavior] += seg.duration_seconds
            track_methods.add(seg.classification_method)
            methods_global.add(seg.classification_method)

        for obs in track_obs:
            # Exclude temporally held frames whose raw label disagreed with `obs.behavior`
            # so per-behaviour confidence averages reflect matching predictions only.
            if not getattr(obs, "smoothed_held", False):
                conf_sums[obs.behavior] += obs.confidence
                conf_counts[obs.behavior] += 1
            track_methods.add(obs.classification_method)
            methods_global.add(obs.classification_method)

        avg_conf_by_behavior: dict[BehaviorLabel, float | None] = {
            b: round(conf_sums[b] / conf_counts[b], 4) if conf_counts[b] > 0 else None
            for b in ALL_BEHAVIORS
        }
        rounded_durations: dict[BehaviorLabel, float] = {
            b: round(dur_by_behavior[b], 4) for b in ALL_BEHAVIORS
        }
        total_track_dur = round(sum(dur_by_behavior.values()), 4)

        first_seen = segs[0].start_time_seconds if segs else (
            track_obs[0].timestamp_seconds if track_obs else 0.0
        )
        last_seen = segs[-1].end_time_seconds if segs else (
            track_obs[-1].timestamp_seconds if track_obs else 0.0
        )

        total_transitions += len(trans)
        timelines.append(
            AnimalBehaviorTimeline(
                job_id=job_id,
                video_id=video_id,
                track_id=tid,
                first_seen_seconds=round(first_seen, 4),
                last_seen_seconds=round(last_seen, 4),
                total_observed_duration_seconds=total_track_dur,
                duration_by_behavior_seconds=rounded_durations,
                average_confidence_by_behavior=avg_conf_by_behavior,
                transition_count=len(trans),
                observation_count=len(track_obs),
                classification_methods_used=sorted(track_methods),
                segments=segs,
                transitions=trans,
            )
        )

    total_animal_time = sum(agg_duration.values())
    rounded_agg_dur: dict[BehaviorLabel, float] = {
        b: round(agg_duration[b], 4) for b in ALL_BEHAVIORS
    }
    dist_percent: dict[BehaviorLabel, float] = {
        b: (
            round((agg_duration[b] / total_animal_time) * 100.0, 2)
            if total_animal_time > 0.0
            else 0.0
        )
        for b in ALL_BEHAVIORS
    }

    total_obs = len(observations)
    unknown_obs = sum(1 for o in observations if o.behavior == "UNKNOWN")
    unknown_pct = round((unknown_obs / total_obs) * 100.0, 2) if total_obs > 0 else 0.0

    analytics_limitations = list(limitations)
    if "heuristic" in methods_global:
        analytics_limitations.append(
            "Heuristic baseline used for behaviour labels (geometry, motion, and zone overlap) — "
            "not scientifically validated without a labeled cattle behaviour classifier."
        )
    analytics_limitations.append(
        "Behaviour observations are activity monitoring indicators, not veterinary diagnoses or welfare scores."
    )

    analytics = VideoBehaviorAnalytics(
        job_id=job_id,
        video_id=video_id,
        video_duration_seconds=round(video_duration_seconds, 4),
        total_temporary_tracking_ids=len(all_track_ids),
        total_observed_animal_time_seconds=round(total_animal_time, 4),
        behavior_distribution_seconds=rounded_agg_dur,
        behavior_distribution_percent=dist_percent,
        total_transitions=total_transitions,
        unknown_observation_percentage=unknown_pct,
        total_behavior_observations=total_obs,
        classification_methods_used=sorted(methods_global),
        processing_duration_seconds=round(processing_duration_seconds, 3),
        limitations=analytics_limitations,
    )

    return timelines, analytics
