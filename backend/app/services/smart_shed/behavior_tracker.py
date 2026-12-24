"""Temporal smoothing and per-track behaviour state machine.

Guarantees:
- Independent state per temporary `track_id`; never mixes two animals.
- Smoothing uses recent majority votes AND requires a candidate behaviour to
  persist for `min_duration_seconds` (real video timestamps) before committing
  a state transition — eliminating rapid frame-to-frame flickering.
- Occlusion gaps exceeding `max_gap_seconds` close the previous segment at its
  last actually observed timestamp; missing time is never counted as confirmed.
- `reset()` clears all state between videos to prevent cross-job leakage.
"""

from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass

from app.schemas.smart_shed import (
    BehaviorLabel,
    BehaviorObservation,
    BehaviorSegment,
    BehaviorTransition,
    ClassificationMethod,
    EvidenceQuality,
)
from app.services.smart_shed.behavior_classifier import BehaviorPrediction


@dataclass(slots=True)
class _OpenSegment:
    track_id: int
    behavior: BehaviorLabel
    start_time: float
    end_time: float
    obs_count: int
    conf_sum: float
    matching_obs_count: int
    matching_conf_sum: float
    evidence_quality: EvidenceQuality
    classification_method: ClassificationMethod

    @property
    def avg_matching_confidence(self) -> float:
        if self.matching_obs_count > 0:
            return self.matching_conf_sum / self.matching_obs_count
        return self.conf_sum / max(self.obs_count, 1)

    def to_schema(self) -> BehaviorSegment:
        return BehaviorSegment(
            track_id=self.track_id,
            behavior=self.behavior,
            start_time_seconds=round(self.start_time, 4),
            end_time_seconds=round(self.end_time, 4),
            duration_seconds=round(max(0.0, self.end_time - self.start_time), 4),
            observation_count=self.obs_count,
            average_confidence=round(self.avg_matching_confidence, 4),
            evidence_quality=self.evidence_quality,
            classification_method=self.classification_method,
        )


@dataclass(slots=True)
class _TrackState:
    window: deque[BehaviorLabel]
    active_segment: _OpenSegment | None = None
    last_seen_time: float | None = None
    first_seen_time: float | None = None
    candidate_label: BehaviorLabel | None = None
    candidate_since: float | None = None
    consecutive_disagreements: int = 0
    observation_count: int = 0


# Direct single-step jumps that commonly arise from jitter/occlusion rather than
# real posture transitions; require slightly longer persistence before committing.
_IMPLAUSIBLE_DIRECT_TRANSITIONS: set[tuple[BehaviorLabel, BehaviorLabel]] = {
    ("LYING", "WALKING"),
    ("WALKING", "LYING"),
}


class TemporalBehaviorTracker:
    """Stateful temporal smoother producing stable behaviour segments and transitions."""

    def __init__(
        self,
        *,
        smoothing_window: int = 5,
        min_duration_seconds: float = 1.0,
        max_gap_seconds: float = 2.0,
        max_hold_observations: int = 6,
    ) -> None:
        if smoothing_window < 1:
            raise ValueError("smoothing_window must be >= 1.")
        if min_duration_seconds < 0:
            raise ValueError("min_duration_seconds must be >= 0.")
        if max_gap_seconds <= 0:
            raise ValueError("max_gap_seconds must be > 0.")
        if max_hold_observations < 1:
            raise ValueError("max_hold_observations must be >= 1.")

        self.smoothing_window = smoothing_window
        self.min_duration_seconds = min_duration_seconds
        self.max_gap_seconds = max_gap_seconds
        self.max_hold_observations = max_hold_observations

        self._states: dict[int, _TrackState] = {}
        self._closed_segments: dict[int, list[BehaviorSegment]] = {}
        self._transitions: dict[int, list[BehaviorTransition]] = {}
        self._observations: list[BehaviorObservation] = []

    def reset(self) -> None:
        """Clear all temporal tracking memory between video jobs."""
        self._states.clear()
        self._closed_segments.clear()
        self._transitions.clear()
        self._observations.clear()

    def _close_active_segment(self, track_id: int, state: _TrackState) -> None:
        if state.active_segment is not None:
            self._closed_segments.setdefault(track_id, []).append(
                state.active_segment.to_schema()
            )
            state.active_segment = None

    def update(
        self,
        *,
        track_id: int,
        frame_number: int,
        timestamp_seconds: float,
        prediction: BehaviorPrediction,
    ) -> BehaviorObservation:
        """Ingest one raw prediction and return the temporally smoothed observation."""
        state = self._states.get(track_id)
        if state is None:
            state = _TrackState(window=deque(maxlen=self.smoothing_window))
            self._states[track_id] = state
            state.first_seen_time = timestamp_seconds

        # Close segment across prolonged occlusion/missing-frame gap without counting gap time.
        if (
            state.last_seen_time is not None
            and (timestamp_seconds - state.last_seen_time) > self.max_gap_seconds
        ):
            self._close_active_segment(track_id, state)
            state.window.clear()
            state.candidate_label = None
            state.candidate_since = None
            state.consecutive_disagreements = 0

        state.window.append(prediction.behavior)
        state.last_seen_time = timestamp_seconds
        state.observation_count += 1

        # Majority vote inside bounded smoothing window.
        counts = Counter(state.window)
        majority_label, majority_count = counts.most_common(1)[0]

        if state.active_segment is None:
            match_cnt = 1 if prediction.behavior == majority_label else 0
            match_sum = prediction.confidence if match_cnt else 0.0
            state.active_segment = _OpenSegment(
                track_id=track_id,
                behavior=majority_label,
                start_time=timestamp_seconds,
                end_time=timestamp_seconds,
                obs_count=1,
                conf_sum=prediction.confidence,
                matching_obs_count=match_cnt,
                matching_conf_sum=match_sum,
                evidence_quality=prediction.evidence_quality,
                classification_method=prediction.classification_method,
            )
            state.candidate_label = None
            state.candidate_since = None
            state.consecutive_disagreements = 0
        else:
            current_label = state.active_segment.behavior
            if prediction.behavior == current_label:
                state.consecutive_disagreements = 0
            else:
                state.consecutive_disagreements += 1

            # Never preserve a stale/incorrect label indefinitely when incoming raw
            # observations consistently disagree (even if alternating between classes).
            stale_release = (
                current_label != "UNKNOWN"
                and state.consecutive_disagreements >= self.max_hold_observations
            )

            if majority_label == current_label and not stale_release:
                state.active_segment.end_time = timestamp_seconds
                state.active_segment.obs_count += 1
                state.active_segment.conf_sum += prediction.confidence
                if prediction.behavior == current_label:
                    state.active_segment.matching_obs_count += 1
                    state.active_segment.matching_conf_sum += prediction.confidence
                state.candidate_label = None
                state.candidate_since = None
            elif stale_release:
                next_label: BehaviorLabel = (
                    majority_label if majority_label != current_label else "UNKNOWN"
                )
                state.active_segment.end_time = timestamp_seconds
                self._close_active_segment(track_id, state)
                self._transitions.setdefault(track_id, []).append(
                    BehaviorTransition(
                        track_id=track_id,
                        from_behavior=current_label,
                        to_behavior=next_label,
                        timestamp_seconds=round(timestamp_seconds, 4),
                        frame_number=frame_number,
                    )
                )
                match_cnt = 1 if prediction.behavior == next_label else 0
                match_sum = prediction.confidence if match_cnt else 0.0
                state.active_segment = _OpenSegment(
                    track_id=track_id,
                    behavior=next_label,
                    start_time=timestamp_seconds,
                    end_time=timestamp_seconds,
                    obs_count=1,
                    conf_sum=prediction.confidence,
                    matching_obs_count=match_cnt,
                    matching_conf_sum=match_sum,
                    evidence_quality=prediction.evidence_quality,
                    classification_method=prediction.classification_method,
                )
                state.candidate_label = None
                state.candidate_since = None
                state.consecutive_disagreements = 0
            else:
                strict_majority = majority_count > (len(state.window) / 2.0)
                if state.candidate_label != majority_label:
                    state.candidate_label = majority_label
                    state.candidate_since = timestamp_seconds

                elapsed_candidate = (
                    timestamp_seconds - (state.candidate_since or timestamp_seconds)
                )
                required_duration = self.min_duration_seconds
                if (current_label, majority_label) in _IMPLAUSIBLE_DIRECT_TRANSITIONS:
                    required_duration = max(required_duration * 1.5, required_duration)

                if strict_majority and elapsed_candidate >= required_duration:
                    state.active_segment.end_time = timestamp_seconds
                    self._close_active_segment(track_id, state)
                    self._transitions.setdefault(track_id, []).append(
                        BehaviorTransition(
                            track_id=track_id,
                            from_behavior=current_label,
                            to_behavior=majority_label,
                            timestamp_seconds=round(timestamp_seconds, 4),
                            frame_number=frame_number,
                        )
                    )
                    match_cnt = 1 if prediction.behavior == majority_label else 0
                    match_sum = prediction.confidence if match_cnt else 0.0
                    state.active_segment = _OpenSegment(
                        track_id=track_id,
                        behavior=majority_label,
                        start_time=timestamp_seconds,
                        end_time=timestamp_seconds,
                        obs_count=1,
                        conf_sum=prediction.confidence,
                        matching_obs_count=match_cnt,
                        matching_conf_sum=match_sum,
                        evidence_quality=prediction.evidence_quality,
                        classification_method=prediction.classification_method,
                    )
                    state.candidate_label = None
                    state.candidate_since = None
                    state.consecutive_disagreements = 0
                else:
                    state.active_segment.end_time = timestamp_seconds
                    state.active_segment.obs_count += 1
                    state.active_segment.conf_sum += prediction.confidence
                    if prediction.behavior == current_label:
                        state.active_segment.matching_obs_count += 1
                        state.active_segment.matching_conf_sum += prediction.confidence

        smoothed_label = state.active_segment.behavior
        smoothed_held = smoothed_label != prediction.behavior
        if smoothed_held:
            # Never attribute a disagreeing raw prediction's confidence or quality
            # (e.g., high-conf LYING or low-conf UNKNOWN) to the held smoothed label.
            obs_confidence = round(state.active_segment.avg_matching_confidence, 4)
            obs_quality: EvidenceQuality = (
                "insufficient" if smoothed_label == "UNKNOWN" else "low"
            )
        else:
            obs_confidence = prediction.confidence
            obs_quality = prediction.evidence_quality

        observation = BehaviorObservation(
            track_id=track_id,
            frame_number=frame_number,
            timestamp_seconds=round(timestamp_seconds, 4),
            behavior=smoothed_label,
            raw_behavior=prediction.behavior,
            confidence=obs_confidence,
            raw_confidence=prediction.confidence,
            evidence_quality=obs_quality,
            raw_evidence_quality=prediction.evidence_quality,
            smoothed_held=smoothed_held,
            classification_method=prediction.classification_method,
            evidence_source=prediction.evidence_source,
            supporting_features=prediction.supporting_features,
            notes=prediction.notes,
        )
        self._observations.append(observation)
        return observation

    def finalize(
        self,
    ) -> tuple[
        dict[int, list[BehaviorSegment]],
        dict[int, list[BehaviorTransition]],
        list[BehaviorObservation],
    ]:
        """Close all remaining open segments at their last observed timestamp."""
        for tid, state in self._states.items():
            self._close_active_segment(tid, state)
        return (
            dict(self._closed_segments),
            dict(self._transitions),
            list(self._observations),
        )
