"""Pydantic v2 schemas for Phase 2 Task 6: Evidence-Based Welfare Assessment Engine."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.smart_shed import BehaviorLabel, ClassificationMethod, EvidenceQuality

WelfareAssessmentStatus = Literal[
    "INSUFFICIENT_EVIDENCE",
    "OBSERVATIONS_AVAILABLE",
    "ATTENTION_REQUIRED",
]

IndicatorStatus = Literal[
    "within_observed_norm",
    "monitor",
    "attention_required",
    "unavailable",
]

WelfareIndicatorName = Literal[
    "resting_pattern",
    "movement_pattern",
    "feeding_activity",
    "drinking_activity",
    "inactivity",
    "observation_reliability",
]


class WelfareAssessmentConfig(BaseModel):
    """Explicit, configurable thresholds driving deterministic welfare evaluation."""

    model_config = ConfigDict(extra="forbid")

    min_observation_duration_seconds: float = Field(default=15.0, ge=1.0)
    min_known_behavior_percent: float = Field(default=60.0, ge=10.0, le=100.0)
    min_average_confidence: float = Field(default=0.50, gt=0.0, le=1.0)
    min_observation_count: int = Field(default=10, ge=1)
    max_gap_seconds: float = Field(default=2.0, gt=0.0)
    attention_lying_bout_seconds: float = Field(default=300.0, ge=5.0)
    attention_inactive_seconds: float = Field(default=180.0, ge=5.0)
    alert_min_confidence: float = Field(default=0.65, gt=0.0, le=1.0)
    alert_min_reliable_observations: int = Field(default=3, ge=1)
    scoring_enabled: bool = False
    score_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "resting_pattern": 0.25,
            "movement_pattern": 0.20,
            "feeding_activity": 0.25,
            "drinking_activity": 0.15,
            "inactivity": 0.15,
        }
    )


class ObservationWindow(BaseModel):
    """Start/end bounds of the evaluated video-time observation window."""

    model_config = ConfigDict(extra="forbid")

    requested_start_seconds: float | None = Field(default=None, ge=0.0)
    requested_end_seconds: float | None = Field(default=None, ge=0.0)
    actual_first_timestamp_seconds: float | None = Field(default=None, ge=0.0)
    actual_last_timestamp_seconds: float | None = Field(default=None, ge=0.0)
    span_seconds: float = Field(default=0.0, ge=0.0)


class BehaviorAggregate(BaseModel):
    """Aggregated non-overlapping duration and confidence for one behaviour label."""

    model_config = ConfigDict(extra="forbid")

    behavior: BehaviorLabel
    duration_seconds: float = Field(..., ge=0.0)
    percent_of_observed_time: float = Field(..., ge=0.0, le=100.0)
    observation_count: int = Field(..., ge=0)
    reliable_observation_count: int = Field(..., ge=0)
    alert_reliable_observation_count: int = Field(
        default=0,
        ge=0,
        description="Non-held, non-insufficient observations meeting `alert_min_confidence`.",
    )
    average_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    longest_bout_seconds: float = Field(..., ge=0.0)
    bout_count: int = Field(..., ge=0)


class WelfareFeatureSummary(BaseModel):
    """Clean, deduplicated, non-overlapping feature summary for one temporary track ID."""

    model_config = ConfigDict(extra="forbid")

    track_id: int = Field(..., ge=0)
    window: ObservationWindow
    total_observed_duration_seconds: float = Field(..., ge=0.0)
    known_behavior_duration_seconds: float = Field(..., ge=0.0)
    unknown_duration_seconds: float = Field(..., ge=0.0)
    known_behavior_percent: float = Field(..., ge=0.0, le=100.0)
    unknown_observation_count: int = Field(..., ge=0)
    total_observations: int = Field(..., ge=0)
    reliable_observations: int = Field(..., ge=0)
    average_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    known_average_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    transition_count: int = Field(..., ge=0)
    distinct_observation_intervals: int = Field(..., ge=0)
    duplicate_observations_removed: int = Field(..., ge=0)
    invalid_observations_skipped: int = Field(..., ge=0)
    overlapping_intervals_collapsed: int = Field(..., ge=0)
    smoothed_held_observations: int = Field(
        default=0,
        ge=0,
        description="Temporally held observations treated as UNKNOWN for welfare evidence integrity.",
    )
    model_based_observations: int = Field(..., ge=0)
    heuristic_observations: int = Field(..., ge=0)
    classification_methods_used: list[ClassificationMethod] = Field(default_factory=list)
    by_behavior: dict[BehaviorLabel, BehaviorAggregate]


class WelfareEvidenceEvaluation(BaseModel):
    """Explicit evaluation of evidence completeness, reliability, and alert eligibility."""

    model_config = ConfigDict(extra="forbid")

    evidence_quality: EvidenceQuality
    is_sufficient_for_assessment: bool
    is_sufficient_for_alert: bool
    completeness_ratio: float = Field(..., ge=0.0, le=1.0)
    insufficiency_reasons: list[str] = Field(default_factory=list)
    quality_warnings: list[str] = Field(default_factory=list)
    classification_methods_used: list[ClassificationMethod] = Field(default_factory=list)


class WelfareIndicatorResult(BaseModel):
    """One explainable welfare monitoring indicator (kept distinct from overall status)."""

    model_config = ConfigDict(extra="forbid")

    indicator: WelfareIndicatorName
    display_name: str
    status: IndicatorStatus
    available: bool
    score: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Null whenever scoring is disabled or evidence is insufficient.",
    )
    weight: float | None = Field(default=None, ge=0.0, le=1.0)
    observed_duration_seconds: float | None = Field(default=None, ge=0.0)
    observed_percent: float | None = Field(default=None, ge=0.0, le=100.0)
    longest_bout_seconds: float | None = Field(default=None, ge=0.0)
    evidence_summary: str
    explanation: str


class AnimalWelfareAssessment(BaseModel):
    """Complete explainable welfare assessment for one temporary animal track ID."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    video_id: str
    track_id: int = Field(..., ge=0)
    assessed_at: datetime
    status: WelfareAssessmentStatus
    scoring_enabled: bool = False
    provisional_score: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description=(
            "Disabled (null) by default and ALWAYS null when status is "
            "INSUFFICIENT_EVIDENCE. Not a scientifically validated welfare score."
        ),
    )
    scoring_note: str
    window: ObservationWindow
    total_observed_duration_seconds: float = Field(..., ge=0.0)
    known_behavior_percent: float = Field(..., ge=0.0, le=100.0)
    behavior_breakdown: dict[BehaviorLabel, BehaviorAggregate]
    evidence: WelfareEvidenceEvaluation
    indicators: list[WelfareIndicatorResult]
    potential_concerns: list[str] = Field(default_factory=list)
    insufficiency_reasons: list[str] = Field(default_factory=list)
    explanation: str
    recommended_action: str
    limitations: list[str] = Field(default_factory=list)
    identity_note: str = (
        "Temporary video-specific tracking ID only — not a permanent animal identity. "
        "Monitoring and decision-support output, not a veterinary diagnosis."
    )


class JobWelfareAssessmentResponse(BaseModel):
    """Welfare assessments for all temporary animal tracks within one processing job."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    video_id: str
    assessed_at: datetime
    total_tracks_assessed: int = Field(..., ge=0)
    status_counts: dict[WelfareAssessmentStatus, int]
    scoring_enabled: bool = False
    assessments: list[AnimalWelfareAssessment] = Field(default_factory=list)
    note: str = (
        "Task 5 behaviour classifications are not yet fully validated against labeled "
        "cattle ground truth. Absence of evidence is always reported as INSUFFICIENT_EVIDENCE."
    )


class WelfareAnalyticsResponse(BaseModel):
    """Aggregate welfare assessment analytics across completed jobs (or a single job)."""

    model_config = ConfigDict(extra="forbid")

    generated_at: datetime
    scope_job_id: str | None = None
    total_jobs_evaluated: int = Field(..., ge=0)
    total_tracks_assessed: int = Field(..., ge=0)
    status_counts: dict[WelfareAssessmentStatus, int]
    evidence_quality_counts: dict[EvidenceQuality, int]
    average_known_behavior_percent: float | None = Field(default=None, ge=0.0, le=100.0)
    scoring_enabled: bool = False
    top_insufficiency_reasons: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Aggregate monitoring summary across temporary video-specific tracks. "
        "Not a veterinary diagnosis or farm cruelty finding."
    )
