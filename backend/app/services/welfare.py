"""Business logic for configurable welfare rules and immutable farm tier snapshots.

Approved Step 4 decisions enforced:
- Decision 1: No hardcoded weights, cutoffs, thresholds, or bonus rates. Rules
  must be explicitly `'approved'` before use. Missing data is never zeroed.
- Decision 2: `calf_care` remains `not_recorded` / `score: null` /
  `included_in_tier: false` until M6 CalfCare is implemented.
- Decision 6: Only active farm `owner` or `veterinarian` may trigger welfare
  tier calculation for a farm (no `coop_admin` or `platform_admin` bypass).
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.identity import Farm, FarmMembership, User
from app.models.welfare import WelfareRuleVersion, WelfareTier
from app.repositories import welfare as welfare_repo
from app.schemas.welfare import WelfareRuleVersionCreate, WelfareTierCalculateRequest
from app.services.audit import record_audit_event
from app.services.exceptions import ConflictError, NotFoundError, UnprocessableError


def _rule_snapshot(rule: WelfareRuleVersion) -> dict[str, Any]:
    return {
        "id": str(rule.id),
        "version_code": rule.version_code,
        "name": rule.name,
        "status": rule.status,
        "active_principles": rule.active_principles,
        "deferred_principles": rule.deferred_principles,
        "approved_by_user_id": (
            str(rule.approved_by_user_id) if rule.approved_by_user_id else None
        ),
        "approved_at": rule.approved_at.isoformat() if rule.approved_at else None,
    }


def _tier_snapshot(tier: WelfareTier) -> dict[str, Any]:
    return {
        "id": str(tier.id),
        "farm_id": str(tier.farm_id),
        "rule_version_id": str(tier.rule_version_id),
        "period_start": tier.period_start.isoformat(),
        "period_end": tier.period_end.isoformat(),
        "tier": tier.tier,
        "critical_floor_breached": tier.critical_floor_breached,
        "calculated_by_user_id": (
            str(tier.calculated_by_user_id) if tier.calculated_by_user_id else None
        ),
    }


def _resolve_tier_from_rule_config(
    *,
    score: Decimal | None,
    rule_config: dict[str, Any],
    critical_floor_breached: bool,
) -> tuple[str, bool]:
    """Evaluate tier strictly from caller-approved `rule_config.tier_cutoffs`.

    Zero hardcoded thresholds: if no cutoffs are configured or no active score
    is available, returns `'not_verified'` rather than inventing a result.
    """
    if score is None:
        return "not_verified", False

    cutoffs = rule_config.get("tier_cutoffs")
    if not isinstance(cutoffs, dict):
        return "not_verified", False

    tier = "not_verified"
    for candidate in ("gold", "silver", "bronze", "needs_support"):
        raw = cutoffs.get(candidate)
        if raw is None:
            continue
        if isinstance(raw, (int, float, str)):
            threshold = Decimal(str(raw))
            if score >= threshold:
                tier = candidate
                break

    if critical_floor_breached and tier in ("gold", "silver"):
        return "bronze", True
    if critical_floor_breached and tier == "not_verified":
        return "not_verified", False
    return tier, critical_floor_breached


def create_rule_version(
    db: Session,
    *,
    actor: User,
    payload: WelfareRuleVersionCreate,
    request_id: str,
) -> WelfareRuleVersion:
    """Create a draft welfare rule version (`platform_admin` enforced at router)."""
    if welfare_repo.get_rule_version_by_code(db, payload.version_code) is not None:
        raise ConflictError("A welfare rule version with this code already exists.")

    rule = WelfareRuleVersion(
        version_code=payload.version_code,
        name=payload.name,
        status="draft",
        active_principles=payload.active_principles,
        deferred_principles=payload.deferred_principles,
        rule_config=payload.rule_config,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
    )
    try:
        db.add(rule)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot="platform_admin",
            entity_type="welfare_rule_version",
            entity_id=rule.id,
            action="create",
            old_value=None,
            new_value=_rule_snapshot(rule),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A welfare rule version with this code already exists."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(rule)
    return rule


def approve_rule_version(
    db: Session,
    *,
    actor: User,
    rule_version_id: uuid.UUID,
    request_id: str,
) -> WelfareRuleVersion:
    """Approve a draft welfare rule version (`platform_admin` enforced at router)."""
    try:
        rule = welfare_repo.get_rule_version_by_id_for_update(db, rule_version_id)
        if rule is None:
            raise NotFoundError("Welfare rule version not found.")
        if rule.status != "draft":
            raise ConflictError("Only draft welfare rule versions can be approved.")

        old_snapshot = _rule_snapshot(rule)
        rule.status = "approved"
        rule.approved_by_user_id = actor.id
        rule.approved_at = datetime.now(timezone.utc)
        new_snapshot = _rule_snapshot(rule)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot="platform_admin",
            entity_type="welfare_rule_version",
            entity_id=rule.id,
            action="approve",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(rule)
    return rule


def calculate_welfare_tier(
    db: Session,
    *,
    actor: User,
    farm: Farm,
    actor_membership: FarmMembership,
    payload: WelfareTierCalculateRequest,
    request_id: str,
) -> WelfareTier:
    """Compute an immutable welfare snapshot (owner/vet only per Decision 6)."""
    rule = welfare_repo.get_rule_version_by_id(db, payload.rule_version_id)
    if rule is None:
        raise NotFoundError("Welfare rule version not found.")
    if rule.status != "approved":
        raise UnprocessableError(
            "Only approved welfare rule versions may be used for calculation."
        )

    repro_score = payload.reproductive_health_score
    tier_label, floor_flag = _resolve_tier_from_rule_config(
        score=repro_score,
        rule_config=rule.rule_config,
        critical_floor_breached=payload.critical_floor_breached,
    )

    # Decisions 1 & 2: feeding, housing, and calf_care (until M6) are NEVER zeroed.
    principle_scores: dict[str, Any] = {
        "reproductive_health": {
            "status": "scored" if repro_score is not None else "not_verified",
            "score": float(repro_score) if repro_score is not None else None,
            "included_in_tier": repro_score is not None,
            "source_phase": "phase_1_records",
        },
        "calf_care": {
            "status": "not_recorded",
            "score": None,
            "included_in_tier": False,
            "source_phase": "phase_1_m6_pending",
        },
        "feeding": {
            "status": "not_recorded",
            "score": None,
            "included_in_tier": False,
            "source_phase": "phase_2_smart_shed",
        },
        "housing": {
            "status": "not_recorded",
            "score": None,
            "included_in_tier": False,
            "source_phase": "phase_2_smart_shed",
        },
    }

    snapshot = WelfareTier(
        farm_id=farm.id,
        rule_version_id=rule.id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        tier=tier_label,
        principle_scores=principle_scores,
        indicator_inputs=payload.indicator_inputs,
        confidence_score=payload.confidence_score,
        confidence_breakdown=payload.confidence_breakdown,
        reasons=payload.reasons,
        critical_floor_breached=floor_flag,
        calculated_at=datetime.now(timezone.utc),
        calculated_by_user_id=actor.id,
    )
    try:
        db.add(snapshot)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="welfare_tier",
            entity_id=snapshot.id,
            action="calculate",
            old_value=None,
            new_value=_tier_snapshot(snapshot),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A welfare tier snapshot already exists for this farm, period, and rule version."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(snapshot)
    return snapshot
