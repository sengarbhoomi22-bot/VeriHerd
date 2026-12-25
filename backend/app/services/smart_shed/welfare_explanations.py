"""Grounded, non-diagnostic human-readable explanation builder for welfare assessments."""

from __future__ import annotations

from app.schemas.smart_shed_welfare import (
    WelfareAssessmentStatus,
    WelfareEvidenceEvaluation,
    WelfareFeatureSummary,
    WelfareIndicatorResult,
)


def build_assessment_explanation(
    *,
    status: WelfareAssessmentStatus,
    features: WelfareFeatureSummary,
    evidence: WelfareEvidenceEvaluation,
    indicators: list[WelfareIndicatorResult],
    potential_concerns: list[str],
) -> tuple[str, str]:
    """Generate `(explanation, recommended_action)` strictly from actual observations.

    Language is deliberately observational and non-diagnostic: never claims
    illness, mastitis, stress, or causes unsupported by video evidence.
    """
    if status == "INSUFFICIENT_EVIDENCE":
        primary_reason = (
            evidence.insufficiency_reasons[0]
            if evidence.insufficiency_reasons
            else "Available observations did not meet minimum quality thresholds."
        )
        explanation = (
            f"Insufficient observation coverage to assess welfare indicators for temporary "
            f"track #{features.track_id} ({features.total_observed_duration_seconds:.1f}s observed, "
            f"{features.known_behavior_percent:.1f}% known behaviour). {primary_reason} "
            "Absence of evidence is not treated as a welfare concern."
        )
        action = (
            "Extend the recorded observation window, improve shed camera angle or lighting, "
            "or perform a brief human visual check before drawing conclusions."
        )
        return explanation, action

    unavailable_names = [
        ind.display_name for ind in indicators if not ind.available
    ]
    unavail_clause = (
        f" Unavailable indicator(s): {', '.join(unavailable_names)}."
        if unavailable_names
        else ""
    )

    if status == "ATTENTION_REQUIRED":
        concerns_text = " ".join(potential_concerns)
        explanation = (
            f"Across {features.total_observed_duration_seconds:.1f}s of observed time "
            f"({features.known_behavior_percent:.1f}% known behaviour, evidence quality: "
            f"{evidence.evidence_quality}), {concerns_text}{unavail_clause} "
            "These observations do not establish a medical diagnosis."
        )
        action = (
            "Human review recommended: verify the animal's comfort, posture, and access to "
            "feed and clean water, and record a manual or veterinary observation if needed."
        )
        return explanation, action

    # OBSERVATIONS_AVAILABLE
    top_parts: list[str] = []
    for label in ("STANDING", "LYING", "WALKING", "FEEDING", "DRINKING", "INACTIVE"):
        agg = features.by_behavior[label]  # type: ignore[index]
        if agg.duration_seconds > 0:
            top_parts.append(f"{label} {agg.percent_of_observed_time:.1f}%")
    breakdown_txt = ", ".join(top_parts) if top_parts else "mixed observed states"
    explanation = (
        f"Summarized {features.total_observed_duration_seconds:.1f}s of observed behaviour "
        f"({features.known_behavior_percent:.1f}% known, {features.transition_count} transition(s), "
        f"evidence quality: {evidence.evidence_quality}): {breakdown_txt}. "
        f"No strong potential welfare concern was established from this observation window.{unavail_clause}"
    )
    action = (
        "Continue routine monitoring. A single short video window does not represent "
        "daily or lifetime animal welfare."
    )
    return explanation, action
