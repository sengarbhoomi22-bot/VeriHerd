"""Explainable, deterministic evidence-based welfare assessment engine (Task 6).

Core principles:
- Strictly independent of OpenCV/YOLO video processing.
- Never confuses absence of evidence with evidence of poor welfare.
- Low-confidence or isolated observations cannot independently trigger alerts.
- Numerical scoring is disabled by default (`scoring_enabled=False`) and always
  returns `null` when status is `INSUFFICIENT_EVIDENCE`.
- Output is monitoring/decision-support only, never veterinary diagnosis.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from typing import Sequence

from app.core.config import Settings
from app.schemas.smart_shed import BehaviorObservation, EvidenceQuality
from app.schemas.smart_shed_welfare import (
    AnimalWelfareAssessment,
    JobWelfareAssessmentResponse,
    WelfareAnalyticsResponse,
    WelfareAssessmentConfig,
    WelfareAssessmentStatus,
    WelfareEvidenceEvaluation,
    WelfareFeatureSummary,
    WelfareIndicatorResult,
)
from app.services.smart_shed.welfare_confidence import evaluate_welfare_evidence
from app.services.smart_shed.welfare_explanations import build_assessment_explanation
from app.services.smart_shed.welfare_features import aggregate_welfare_features

_DEFAULT_WEIGHTS: dict[str, float] = {
    "resting_pattern": 0.25,
    "movement_pattern": 0.20,
    "feeding_activity": 0.25,
    "drinking_activity": 0.15,
    "inactivity": 0.15,
}


def build_welfare_config_from_settings(
    settings: Settings,
    *,
    min_duration_seconds: float | None = None,
    enable_scoring: bool | None = None,
) -> WelfareAssessmentConfig:
    """Create a validated `WelfareAssessmentConfig` from centralized app settings."""
    weights = dict(_DEFAULT_WEIGHTS)
    raw_weights = getattr(settings, "SMART_SHED_WELFARE_SCORE_WEIGHTS", "")
    if raw_weights:
        try:
            parsed = json.loads(raw_weights)
            if isinstance(parsed, dict):
                weights = {str(k): max(0.0, float(v)) for k, v in parsed.items()}
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    return WelfareAssessmentConfig(
        min_observation_duration_seconds=(
            min_duration_seconds
            if min_duration_seconds is not None
            else settings.SMART_SHED_WELFARE_MIN_DURATION_SECONDS
        ),
        min_known_behavior_percent=settings.SMART_SHED_WELFARE_MIN_KNOWN_PERCENT,
        min_average_confidence=settings.SMART_SHED_WELFARE_MIN_CONFIDENCE,
        min_observation_count=settings.SMART_SHED_WELFARE_MIN_OBSERVATIONS,
        max_gap_seconds=settings.SMART_SHED_WELFARE_MAX_GAP_SECONDS,
        attention_lying_bout_seconds=settings.SMART_SHED_WELFARE_ATTENTION_LYING_BOUT_SECONDS,
        attention_inactive_seconds=settings.SMART_SHED_WELFARE_ATTENTION_INACTIVE_SECONDS,
        alert_min_confidence=settings.SMART_SHED_WELFARE_ALERT_MIN_CONFIDENCE,
        alert_min_reliable_observations=settings.SMART_SHED_WELFARE_ALERT_MIN_RELIABLE_OBSERVATIONS,
        scoring_enabled=(
            enable_scoring
            if enable_scoring is not None
            else settings.SMART_SHED_WELFARE_SCORING_ENABLED
        ),
        score_weights=weights,
    )


def _evaluate_indicators(
    features: WelfareFeatureSummary,
    evidence: WelfareEvidenceEvaluation,
    config: WelfareAssessmentConfig,
) -> tuple[list[WelfareIndicatorResult], list[str]]:
    """Evaluate all 6 monitoring indicators and collect grounded potential concerns."""
    indicators: list[WelfareIndicatorResult] = []
    concerns: list[str] = []

    heuristic_only = (
        features.heuristic_observations > 0 and features.model_based_observations == 0
    )
    can_alert = evidence.is_sufficient_for_alert
    w = config.score_weights

    # 1. Resting pattern (LYING)
    lying = features.by_behavior["LYING"]
    if not evidence.is_sufficient_for_assessment:
        indicators.append(
            WelfareIndicatorResult(
                indicator="resting_pattern",
                display_name="Resting Pattern",
                status="unavailable",
                available=False,
                weight=w.get("resting_pattern"),
                evidence_summary="Insufficient overall observation coverage.",
                explanation="Resting pattern could not be reliably assessed from this window.",
            )
        )
    else:
        lying_reliable_alert = (
            can_alert
            and lying.alert_reliable_observation_count >= config.alert_min_reliable_observations
            and (lying.average_confidence or 0.0) >= config.alert_min_confidence
            and lying.longest_bout_seconds >= config.attention_lying_bout_seconds
            and not heuristic_only
        )
        if lying_reliable_alert:
            status_r = "attention_required"
            concerns.append(
                f"Repeated or prolonged lying observations were recorded "
                f"(longest continuous bout {lying.longest_bout_seconds:.1f}s)."
            )
            expl_r = (
                "Prolonged lying bout exceeded the configured review threshold with reliable "
                "visual observations. Prolonged lying is not automatically unhealthy; human review recommended."
            )
        elif lying.observation_count > 0 and lying.longest_bout_seconds >= config.attention_lying_bout_seconds:
            status_r = "monitor"
            expl_r = (
                "Extended lying duration was recorded, but evidence is heuristic-only or below "
                "alert confidence; not flagged as a concern."
            )
        else:
            status_r = "within_observed_norm"
            expl_r = (
                "Observed lying duration is recorded for monitoring without establishing a concern."
                + (" Note: heuristic posture labels are not ground-truth validated." if heuristic_only else "")
            )
        indicators.append(
            WelfareIndicatorResult(
                indicator="resting_pattern",
                display_name="Resting Pattern",
                status=status_r,
                available=True,
                weight=w.get("resting_pattern"),
                observed_duration_seconds=lying.duration_seconds,
                observed_percent=lying.percent_of_observed_time,
                longest_bout_seconds=lying.longest_bout_seconds,
                evidence_summary=(
                    f"{lying.observation_count} observation(s), {lying.duration_seconds:.1f}s "
                    f"({lying.percent_of_observed_time:.1f}%), longest bout {lying.longest_bout_seconds:.1f}s."
                ),
                explanation=expl_r,
            )
        )

    # 2. Movement pattern (WALKING + STANDING)
    walking = features.by_behavior["WALKING"]
    standing = features.by_behavior["STANDING"]
    if not evidence.is_sufficient_for_assessment:
        indicators.append(
            WelfareIndicatorResult(
                indicator="movement_pattern",
                display_name="Movement Pattern",
                status="unavailable",
                available=False,
                weight=w.get("movement_pattern"),
                evidence_summary="Insufficient overall observation coverage.",
                explanation="Insufficient observation coverage to assess movement patterns.",
            )
        )
    else:
        move_dur = round(walking.duration_seconds + standing.duration_seconds, 4)
        move_pct = round(walking.percent_of_observed_time + standing.percent_of_observed_time, 2)
        indicators.append(
            WelfareIndicatorResult(
                indicator="movement_pattern",
                display_name="Movement Pattern",
                status="within_observed_norm",
                available=True,
                weight=w.get("movement_pattern"),
                observed_duration_seconds=move_dur,
                observed_percent=min(100.0, move_pct),
                longest_bout_seconds=max(walking.longest_bout_seconds, standing.longest_bout_seconds),
                evidence_summary=(
                    f"WALKING {walking.duration_seconds:.1f}s ({walking.percent_of_observed_time:.1f}%), "
                    f"STANDING {standing.duration_seconds:.1f}s ({standing.percent_of_observed_time:.1f}%), "
                    f"{features.transition_count} transition(s)."
                ),
                explanation=(
                    "Standing and walking durations are descriptive only and are not treated as "
                    "automatically positive or negative."
                ),
            )
        )

    # 3. Feeding activity (confirmed FEEDING observations only — NEVER zone proximity alone
    #    and never mark posture-only models as monitoring feeding when 0 FEEDING obs exist)
    feeding = features.by_behavior["FEEDING"]
    if not evidence.is_sufficient_for_assessment or feeding.observation_count == 0:
        indicators.append(
            WelfareIndicatorResult(
                indicator="feeding_activity",
                display_name="Feeding Activity",
                status="unavailable",
                available=False,
                weight=w.get("feeding_activity"),
                evidence_summary=(
                    "No confirmed model-based FEEDING observations available."
                    if evidence.is_sufficient_for_assessment
                    else "Insufficient observation coverage."
                ),
                explanation=(
                    "Feeding activity could not be reliably established. Proximity to a "
                    "feeding zone alone is never treated as confirmed feeding, and posture-only "
                    "models do not validate feeding behaviour."
                ),
            )
        )
    else:
        indicators.append(
            WelfareIndicatorResult(
                indicator="feeding_activity",
                display_name="Feeding Activity",
                status="within_observed_norm" if feeding.duration_seconds > 0 else "monitor",
                available=True,
                weight=w.get("feeding_activity"),
                observed_duration_seconds=feeding.duration_seconds,
                observed_percent=feeding.percent_of_observed_time,
                longest_bout_seconds=feeding.longest_bout_seconds,
                evidence_summary=(
                    f"{feeding.observation_count} confirmed observation(s), "
                    f"{feeding.duration_seconds:.1f}s ({feeding.percent_of_observed_time:.1f}%)."
                ),
                explanation=(
                    "Confirmed feeding observations recorded during the window."
                    if feeding.duration_seconds > 0
                    else "No confirmed feeding occurred in this short window; absence during a brief clip does not indicate restricted feeding."
                ),
            )
        )

    # 4. Drinking activity (confirmed DRINKING observations only — NEVER zone proximity alone
    #    and never mark posture-only models as monitoring drinking when 0 DRINKING obs exist)
    drinking = features.by_behavior["DRINKING"]
    if not evidence.is_sufficient_for_assessment or drinking.observation_count == 0:
        indicators.append(
            WelfareIndicatorResult(
                indicator="drinking_activity",
                display_name="Drinking Activity",
                status="unavailable",
                available=False,
                weight=w.get("drinking_activity"),
                evidence_summary=(
                    "No confirmed model-based DRINKING observations available."
                    if evidence.is_sufficient_for_assessment
                    else "Insufficient observation coverage."
                ),
                explanation=(
                    "Drinking activity could not be reliably established. Proximity to a "
                    "water zone alone is never treated as confirmed drinking, and posture-only "
                    "models do not validate drinking behaviour."
                ),
            )
        )
    else:
        indicators.append(
            WelfareIndicatorResult(
                indicator="drinking_activity",
                display_name="Drinking Activity",
                status="within_observed_norm" if drinking.duration_seconds > 0 else "monitor",
                available=True,
                weight=w.get("drinking_activity"),
                observed_duration_seconds=drinking.duration_seconds,
                observed_percent=drinking.percent_of_observed_time,
                longest_bout_seconds=drinking.longest_bout_seconds,
                evidence_summary=(
                    f"{drinking.observation_count} confirmed observation(s), "
                    f"{drinking.duration_seconds:.1f}s ({drinking.percent_of_observed_time:.1f}%)."
                ),
                explanation=(
                    "Confirmed drinking observations recorded during the window."
                    if drinking.duration_seconds > 0
                    else "No confirmed drinking occurred in this short window; drinking is episodic and requires longer monitoring."
                ),
            )
        )

    # 5. Inactivity (reliable INACTIVE observations only — never assumes missing = inactive)
    inactive = features.by_behavior["INACTIVE"]
    if not evidence.is_sufficient_for_assessment:
        indicators.append(
            WelfareIndicatorResult(
                indicator="inactivity",
                display_name="Inactivity",
                status="unavailable",
                available=False,
                weight=w.get("inactivity"),
                evidence_summary="Insufficient overall observation coverage.",
                explanation="Inactivity could not be assessed; missing frames are never treated as inactivity.",
            )
        )
    else:
        inactivity_alert = (
            can_alert
            and inactive.alert_reliable_observation_count >= config.alert_min_reliable_observations
            and (inactive.average_confidence or 0.0) >= config.alert_min_confidence
            and inactive.longest_bout_seconds >= config.attention_inactive_seconds
            and not heuristic_only
        )
        if inactivity_alert:
            status_i = "attention_required"
            concerns.append(
                f"Repeated sustained inactivity observations were recorded "
                f"(longest bout {inactive.longest_bout_seconds:.1f}s)."
            )
            expl_i = (
                "Reliable low-movement observations persisted beyond the configured review "
                "threshold. Activity descriptor only — human review recommended."
            )
        elif inactive.observation_count > 0:
            status_i = "monitor"
            expl_i = (
                "Low-movement observations were recorded, but below alert duration or confidence thresholds."
            )
        else:
            status_i = "within_observed_norm"
            expl_i = "No sustained inactivity bouts recorded during observed intervals."

        indicators.append(
            WelfareIndicatorResult(
                indicator="inactivity",
                display_name="Inactivity",
                status=status_i,
                available=True,
                weight=w.get("inactivity"),
                observed_duration_seconds=inactive.duration_seconds,
                observed_percent=inactive.percent_of_observed_time,
                longest_bout_seconds=inactive.longest_bout_seconds,
                evidence_summary=(
                    f"{inactive.observation_count} observation(s), {inactive.duration_seconds:.1f}s "
                    f"({inactive.percent_of_observed_time:.1f}%), longest bout {inactive.longest_bout_seconds:.1f}s."
                ),
                explanation=expl_i,
            )
        )

    # 6. Observation reliability (always available as meta-indicator)
    indicators.append(
        WelfareIndicatorResult(
            indicator="observation_reliability",
            display_name="Observation Reliability",
            status=(
                "within_observed_norm"
                if evidence.evidence_quality in {"high", "moderate"}
                else "monitor"
                if evidence.evidence_quality == "low"
                else "unavailable"
            ),
            available=features.total_observations > 0,
            weight=None,
            observed_duration_seconds=features.known_behavior_duration_seconds,
            observed_percent=features.known_behavior_percent,
            evidence_summary=(
                f"{features.total_observations} observation(s) across "
                f"{features.distinct_observation_intervals} interval(s); "
                f"known={features.known_behavior_percent:.1f}%, "
                f"quality={evidence.evidence_quality}."
            ),
            explanation=(
                f"Completeness ratio {evidence.completeness_ratio:.2f}. "
                f"Methods: {', '.join(features.classification_methods_used) or 'none'}."
            ),
        )
    )

    return indicators, concerns


def _compute_optional_score(
    status: WelfareAssessmentStatus,
    indicators: list[WelfareIndicatorResult],
    config: WelfareAssessmentConfig,
) -> tuple[float | None, str]:
    """Optional provisional scoring — disabled by default and never disguises missing data.

    Formula when explicitly enabled and `status != INSUFFICIENT_EVIDENCE`:
    - Only available scored indicators (excluding `observation_reliability`) participate.
    - Neutral status (`within_observed_norm`) -> 80.0, `monitor` -> 65.0,
      `attention_required` -> 40.0 (illustrative monitoring index only, NOT validated!).
    - Weights are re-normalized over available indicators so missing/unavailable
      categories (e.g., feeding/drinking) are never penalized as negative behaviour.
    """
    if not config.scoring_enabled:
        return (
            None,
            "Numerical welfare scoring is disabled by default because Task 5 behaviour "
            "classifications are not yet fully validated against labeled cattle ground truth.",
        )

    if status == "INSUFFICIENT_EVIDENCE":
        return (
            None,
            "Numerical score suppressed (null) because evidence is insufficient — VeriHerd "
            "never assigns a low score to disguise missing or low-quality observations.",
        )

    status_points = {
        "within_observed_norm": 80.0,
        "monitor": 65.0,
        "attention_required": 40.0,
    }
    weighted_sum = 0.0
    weight_total = 0.0

    for ind in indicators:
        if ind.indicator == "observation_reliability" or not ind.available:
            continue
        w = float(ind.weight or 0.0)
        if w <= 0.0:
            continue
        pts = status_points.get(ind.status)
        if pts is None:
            continue
        ind.score = pts
        weighted_sum += pts * w
        weight_total += w

    if weight_total <= 0.0:
        return None, "No weighted indicators had sufficient evidence to compute a score."

    score = round(weighted_sum / weight_total, 2)
    return (
        score,
        "Provisional unvalidated monitoring index re-normalized across available indicators "
        "only. Unavailable indicators and UNKNOWN behaviour are not penalized.",
    )


def assess_animal_welfare(
    observations: Sequence[BehaviorObservation],
    *,
    job_id: str,
    video_id: str,
    track_id: int,
    config: WelfareAssessmentConfig | None = None,
    window_start_seconds: float | None = None,
    window_end_seconds: float | None = None,
) -> AnimalWelfareAssessment:
    """Produce a deterministic, explainable welfare assessment for one temporary track ID."""
    cfg = config or WelfareAssessmentConfig()
    features = aggregate_welfare_features(
        observations,
        track_id=track_id,
        config=cfg,
        window_start_seconds=window_start_seconds,
        window_end_seconds=window_end_seconds,
    )
    evidence = evaluate_welfare_evidence(features, cfg)
    indicators, concerns = _evaluate_indicators(features, evidence, cfg)

    if not evidence.is_sufficient_for_assessment:
        status: WelfareAssessmentStatus = "INSUFFICIENT_EVIDENCE"
    elif concerns:
        status = "ATTENTION_REQUIRED"
    else:
        status = "OBSERVATIONS_AVAILABLE"

    score, scoring_note = _compute_optional_score(status, indicators, cfg)
    explanation, action = build_assessment_explanation(
        status=status,
        features=features,
        evidence=evidence,
        indicators=indicators,
        potential_concerns=concerns,
    )

    limitations = [
        "Temporary ByteTrack IDs are video-specific estimates, not permanent livestock identities.",
        "One short video window cannot represent an animal's daily or lifetime welfare.",
        "Task 5 behaviour classifications are not yet fully validated against ground-truth labels across all categories.",
        "Proximity to feeding or water zones alone never establishes confirmed feeding or drinking.",
    ]
    limitations.extend(evidence.quality_warnings)

    return AnimalWelfareAssessment(
        job_id=job_id,
        video_id=video_id,
        track_id=track_id,
        assessed_at=datetime.now(timezone.utc),
        status=status,
        scoring_enabled=cfg.scoring_enabled,
        provisional_score=score,
        scoring_note=scoring_note,
        window=features.window,
        total_observed_duration_seconds=features.total_observed_duration_seconds,
        known_behavior_percent=features.known_behavior_percent,
        behavior_breakdown=features.by_behavior,
        evidence=evidence,
        indicators=indicators,
        potential_concerns=concerns,
        insufficiency_reasons=evidence.insufficiency_reasons,
        explanation=explanation,
        recommended_action=action,
        limitations=limitations,
    )


def assess_job_welfare(
    observations: Sequence[BehaviorObservation],
    *,
    job_id: str,
    video_id: str,
    config: WelfareAssessmentConfig | None = None,
    window_start_seconds: float | None = None,
    window_end_seconds: float | None = None,
) -> JobWelfareAssessmentResponse:
    """Assess every temporary track ID present in one completed Smart Shed job."""
    cfg = config or WelfareAssessmentConfig()
    track_ids = sorted(
        {
            o.track_id
            for o in observations
            if getattr(o, "track_id", None) is not None and o.track_id >= 0
        }
    )

    assessments = [
        assess_animal_welfare(
            observations,
            job_id=job_id,
            video_id=video_id,
            track_id=tid,
            config=cfg,
            window_start_seconds=window_start_seconds,
            window_end_seconds=window_end_seconds,
        )
        for tid in track_ids
    ]

    status_counts: dict[WelfareAssessmentStatus, int] = {
        "INSUFFICIENT_EVIDENCE": 0,
        "OBSERVATIONS_AVAILABLE": 0,
        "ATTENTION_REQUIRED": 0,
    }
    for a in assessments:
        status_counts[a.status] += 1

    return JobWelfareAssessmentResponse(
        job_id=job_id,
        video_id=video_id,
        assessed_at=datetime.now(timezone.utc),
        total_tracks_assessed=len(assessments),
        status_counts=status_counts,
        scoring_enabled=cfg.scoring_enabled,
        assessments=assessments,
    )


def aggregate_welfare_analytics(
    assessments: Sequence[AnimalWelfareAssessment],
    *,
    total_jobs_evaluated: int,
    scope_job_id: str | None = None,
    scoring_enabled: bool = False,
) -> WelfareAnalyticsResponse:
    """Aggregate status counts and evidence quality across one or more jobs."""
    status_counts: dict[WelfareAssessmentStatus, int] = {
        "INSUFFICIENT_EVIDENCE": 0,
        "OBSERVATIONS_AVAILABLE": 0,
        "ATTENTION_REQUIRED": 0,
    }
    quality_counts: dict[EvidenceQuality, int] = {
        "insufficient": 0,
        "low": 0,
        "moderate": 0,
        "high": 0,
    }
    reason_counter: Counter[str] = Counter()
    known_pct_sum = 0.0

    for a in assessments:
        status_counts[a.status] += 1
        quality_counts[a.evidence.evidence_quality] += 1
        known_pct_sum += a.known_behavior_percent
        for r in a.insufficiency_reasons:
            reason_counter[r] += 1

    avg_known = (
        round(known_pct_sum / len(assessments), 2) if assessments else None
    )

    return WelfareAnalyticsResponse(
        generated_at=datetime.now(timezone.utc),
        scope_job_id=scope_job_id,
        total_jobs_evaluated=total_jobs_evaluated,
        total_tracks_assessed=len(assessments),
        status_counts=status_counts,
        evidence_quality_counts=quality_counts,
        average_known_behavior_percent=avg_known,
        scoring_enabled=scoring_enabled,
        top_insufficiency_reasons=[r for r, _ in reason_counter.most_common(5)],
    )
