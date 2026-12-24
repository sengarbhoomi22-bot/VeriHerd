"""Evidence quality and assessment confidence evaluation for VeriHerd."""

from __future__ import annotations

from app.schemas.smart_shed import EvidenceQuality
from app.schemas.smart_shed_welfare import (
    WelfareAssessmentConfig,
    WelfareEvidenceEvaluation,
    WelfareFeatureSummary,
)


def evaluate_welfare_evidence(
    features: WelfareFeatureSummary,
    config: WelfareAssessmentConfig,
) -> WelfareEvidenceEvaluation:
    """Evaluate whether observed evidence supports an assessment or alert.

    Core ethical rule:
    Absence or weakness of evidence yields `is_sufficient_for_assessment=False`
    and `evidence_quality='insufficient'`. Low-confidence or heuristic-only
    observations alone cannot trigger high-confidence attention alerts.
    """
    reasons: list[str] = []
    warnings: list[str] = []

    if features.total_observations == 0:
        return WelfareEvidenceEvaluation(
            evidence_quality="insufficient",
            is_sufficient_for_assessment=False,
            is_sufficient_for_alert=False,
            completeness_ratio=0.0,
            insufficiency_reasons=[
                "No valid behaviour observations were recorded for this tracking ID in the requested window."
            ],
            quality_warnings=[],
            classification_methods_used=[],
        )

    if features.total_observations < config.min_observation_count:
        reasons.append(
            f"Too few observations ({features.total_observations} recorded; "
            f"minimum {config.min_observation_count} required)."
        )

    if features.total_observed_duration_seconds < config.min_observation_duration_seconds:
        reasons.append(
            f"Observation duration is too short ({features.total_observed_duration_seconds:.1f}s "
            f"observed; minimum {config.min_observation_duration_seconds:.1f}s required)."
        )

    if features.known_behavior_percent < config.min_known_behavior_percent:
        reasons.append(
            f"Known behaviour coverage is too low ({features.known_behavior_percent:.1f}%; "
            f"minimum {config.min_known_behavior_percent:.1f}% required)."
        )

    known_conf = features.known_average_confidence
    if known_conf is None or known_conf < config.min_average_confidence:
        conf_txt = f"{known_conf:.2f}" if known_conf is not None else "unavailable"
        reasons.append(
            f"Average confidence of known behaviours is insufficient ({conf_txt}; "
            f"minimum {config.min_average_confidence:.2f} required)."
        )

    if features.invalid_observations_skipped > 0:
        warnings.append(
            f"Skipped {features.invalid_observations_skipped} observation(s) with missing or invalid timestamps."
        )
    if features.duplicate_observations_removed > 0:
        warnings.append(
            f"Deduplicated {features.duplicate_observations_removed} overlapping/duplicate observation(s)."
        )
    if features.smoothed_held_observations > 0:
        warnings.append(
            f"Treated {features.smoothed_held_observations} temporally held observation(s) "
            "as UNKNOWN for welfare durations, bouts, known percentage, and reliability counts."
        )

    heuristic_only = (
        features.heuristic_observations > 0 and features.model_based_observations == 0
    )
    if heuristic_only:
        warnings.append(
            "Observations rely solely on Task 5's unvalidated heuristic baseline "
            "(not a trained visual behaviour classifier); evidence quality is capped at 'moderate'."
        )

    # Informational completeness ratio (NOT a welfare score)
    dur_ratio = min(
        1.0,
        features.total_observed_duration_seconds
        / max(config.min_observation_duration_seconds, 1e-6),
    )
    obs_ratio = min(
        1.0, features.total_observations / max(config.min_observation_count, 1)
    )
    known_ratio = min(1.0, features.known_behavior_percent / 100.0)
    conf_ratio = min(
        1.0, (known_conf or 0.0) / max(config.min_average_confidence, 1e-6)
    )
    completeness_ratio = round(
        (dur_ratio * 0.30) + (obs_ratio * 0.20) + (known_ratio * 0.30) + (conf_ratio * 0.20),
        4,
    )

    sufficient = len(reasons) == 0

    if not sufficient:
        quality: EvidenceQuality = "insufficient"
    elif (
        not heuristic_only
        and features.known_behavior_percent >= 85.0
        and (known_conf or 0.0) >= 0.75
        and features.total_observed_duration_seconds
        >= config.min_observation_duration_seconds * 2.0
    ):
        quality = "high"
    elif (
        features.known_behavior_percent >= 75.0
        and (known_conf or 0.0) >= max(0.60, config.min_average_confidence)
    ):
        quality = "moderate"
    else:
        quality = "low"

    # Stricter gate for triggering ATTENTION_REQUIRED alerts:
    # must be sufficient AND have enough reliable observations above alert_min_confidence.
    sufficient_for_alert = (
        sufficient
        and features.reliable_observations >= config.alert_min_reliable_observations
        and (known_conf or 0.0) >= config.alert_min_confidence
    )

    return WelfareEvidenceEvaluation(
        evidence_quality=quality,
        is_sufficient_for_assessment=sufficient,
        is_sufficient_for_alert=sufficient_for_alert,
        completeness_ratio=completeness_ratio,
        insufficiency_reasons=reasons,
        quality_warnings=warnings,
        classification_methods_used=list(features.classification_methods_used),
    )
