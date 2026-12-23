"""Deterministic, Option-A-scoped DB retrieval service for lifetime health summaries.

Approved Decision 1:
- Zero external LLM providers, API keys, paid services, or AI SDKs.
- Every factual statement cites an exact database record/Event ID.
- Returns explicit insufficient-evidence response when no records exist.
- Never fabricates medical history, diagnoses, or treatment prescriptions.
"""

from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.models.ai import AiSummary
from app.models.identity import User
from app.repositories import ai as ai_repo
from app.repositories import animals as animals_repo
from app.repositories import interventions as interventions_repo
from app.repositories import recovery as recovery_repo
from app.repositories import reproduction as repro_repo
from app.schemas.ai import AiSummaryCreate
from app.services.animals import get_animal_for_actor, require_active_farm_member
from app.services.audit import record_audit_event
from app.services.exceptions import NotFoundError

DISCLAIMER_LABEL = (
    "Record summary only — retrieved from saved farm records; not veterinary advice, "
    "diagnosis, or treatment prescription."
)
_RETRIEVAL_LIMIT = 50


def generate_grounded_summary(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    payload: AiSummaryCreate,
    request_id: str,
) -> AiSummary:
    """Generate and persist a deterministic cited summary for `animal_id` (Option A)."""
    animal = animals_repo.get_animal_by_id(db, animal_id)
    if animal is None:
        raise NotFoundError("Animal not found.")

    try:
        farm, membership = require_active_farm_member(
            db, actor, animal.current_farm_id
        )
    except NotFoundError as exc:
        raise NotFoundError("Animal not found.") from exc

    events, _ = repro_repo.list_reproductive_events_for_animal_and_farm(
        db, animal.id, farm.id, limit=_RETRIEVAL_LIMIT, offset=0
    )
    event_ids = [e.id for e in events]
    complications = repro_repo.list_complications_for_events_and_farm(
        db, event_ids, farm.id
    )
    cases, _ = recovery_repo.list_farm_recovery_cases(
        db, farm.id, limit=_RETRIEVAL_LIMIT, offset=0, animal_id=animal.id
    )
    interventions, _ = interventions_repo.list_interventions_for_animal_and_farm(
        db, animal.id, farm.id, limit=_RETRIEVAL_LIMIT, offset=0
    )

    citations: list[str] = []
    lines: list[str] = []

    for e in events:
        eid = str(e.id)
        citations.append(eid)
        lines.append(
            f"Reproductive event [{eid}]: {e.event_type} on {e.occurred_at.date().isoformat()} "
            f"(verification: {e.vet_verification_status})."
        )
    for c in complications:
        cid = str(c.id)
        citations.append(cid)
        lines.append(
            f"Complication [{cid}] linked to event [{c.reproductive_event_id}]: "
            f"severity={c.severity}, vet_approved_category={c.vet_approved_category}."
        )
    for rc in cases:
        rcid = str(rc.id)
        citations.append(rcid)
        lines.append(
            f"Recovery case [{rcid}] linked to event [{rc.linked_event_id}]: "
            f"status={rc.status}, opened={rc.opened_at.date().isoformat()}."
        )
    for itv in interventions:
        iid = str(itv.id)
        citations.append(iid)
        lines.append(
            f"Intervention [{iid}]: {itv.intervention_type} on {itv.occurred_at.date().isoformat()} "
            f"(reason: {itv.clinical_reason}; verification: {itv.vet_verification_status})."
        )

    retrieval_scope: dict[str, Any] = {
        "animal_id": str(animal.id),
        "farm_id": str(farm.id),
        "policy": "option_a_current_farm_only",
        "counts": {
            "reproductive_events": len(events),
            "complications": len(complications),
            "recovery_cases": len(cases),
            "interventions": len(interventions),
        },
    }

    if not citations:
        is_insufficient = True
        status = "insufficient_evidence"
        summary_text = (
            "Not enough information: no reproductive events, complications, "
            "recovery cases, or interventions are recorded for this animal on the "
            "current authorized farm."
        )
    else:
        is_insufficient = False
        status = "completed"
        summary_text = "\n".join(lines)

    summary = AiSummary(
        animal_id=animal.id,
        farm_id=farm.id,
        requested_by_user_id=actor.id,
        question_text=payload.question_text,
        summary_text=summary_text,
        retrieval_method="scoped_db_retrieval",
        retrieval_scope=retrieval_scope,
        source_event_ids=citations,
        is_insufficient_evidence=is_insufficient,
        model_name=None,
        disclaimer_label=DISCLAIMER_LABEL,
        status=status,
        created_at=datetime.now(timezone.utc),
    )
    try:
        db.add(summary)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="ai_summary",
            entity_id=summary.id,
            action="generate",
            old_value=None,
            new_value={
                "id": str(summary.id),
                "animal_id": str(animal.id),
                "farm_id": str(farm.id),
                "status": summary.status,
                "citation_count": len(citations),
                "is_insufficient_evidence": is_insufficient,
            },
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(summary)
    return summary


def list_ai_summaries_for_actor(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    limit: int,
    offset: int,
    request_id: str,
) -> tuple[list[AiSummary], int]:
    """List Option-A-scoped summaries and audit each retrieved summary read.

    Follows the `passport.shared_read` precedent: the GET commits one
    `ai_summary.read` audit event per returned summary inside the request
    transaction; any audit/commit failure rolls back and propagates so the
    read is never reported as successful without its audit record.
    """
    animal, farm, membership = get_animal_for_actor(
        db, actor=actor, animal_id=animal_id
    )
    items, total = ai_repo.list_ai_summaries_for_animal_and_farm(
        db, animal.id, farm.id, limit=limit, offset=offset
    )
    try:
        for summary in items:
            record_audit_event(
                db,
                actor_user_id=actor.id,
                actor_role_snapshot=membership.membership_role,
                farm_id=farm.id,
                cooperative_id=farm.cooperative_id,
                entity_type="ai_summary",
                entity_id=summary.id,
                action="ai_summary.read",
                old_value=None,
                new_value={
                    "animal_id": str(animal.id),
                    "access_mode": "read",
                },
                request_id=request_id,
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return items, total
