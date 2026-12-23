"""Business logic for intervention logs and drug declarations (Step 3 / Decision 4).

Strict invariants:
- No AI-generated prescriptions, treatment recommendations, or dosage suggestions.
- Farmer declarations always start `'not_verified'`.
- Only an active farm `veterinarian` may verify or flag interventions and drug
  declarations (zero `platform_admin` clinical bypass).
- Option A historical isolation: records stay bound to originating `farm_id`.
"""

from datetime import datetime, timedelta, timezone
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.models.identity import Farm, FarmMembership, User
from app.models.interventions import DrugDeclaration, InterventionLog
from app.repositories import animals as animals_repo
from app.repositories import identity as identity_repo
from app.repositories import interventions as interventions_repo
from app.repositories import media as media_repo
from app.repositories import recovery as recovery_repo
from app.repositories import reproduction as repro_repo
from app.schemas.interventions import (
    DrugDeclarationCreate,
    DrugDeclarationVerificationRequest,
    InterventionCreate,
    InterventionVerificationRequest,
)
from app.services.animals import require_active_farm_member
from app.services.audit import record_audit_event
from app.services.exceptions import (
    ConflictError,
    NotFoundError,
    UnprocessableError,
)

_FUTURE_SKEW = timedelta(minutes=5)
_WRITE_ROLES: frozenset[str] = frozenset({"owner", "farmer", "veterinarian"})
_VET_ONLY_ROLES: frozenset[str] = frozenset({"veterinarian"})


def _intervention_snapshot(item: InterventionLog) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "animal_id": str(item.animal_id),
        "farm_id": str(item.farm_id),
        "reproductive_event_id": (
            str(item.reproductive_event_id) if item.reproductive_event_id else None
        ),
        "recovery_case_id": (
            str(item.recovery_case_id) if item.recovery_case_id else None
        ),
        "intervention_type": item.intervention_type,
        "clinical_reason": item.clinical_reason,
        "practitioner_user_id": str(item.practitioner_user_id),
        "prescription_file_id": (
            str(item.prescription_file_id) if item.prescription_file_id else None
        ),
        "occurred_at": item.occurred_at.isoformat(),
        "recorded_by_user_id": str(item.recorded_by_user_id),
        "vet_verification_status": item.vet_verification_status,
        "verified_by_vet_id": (
            str(item.verified_by_vet_id) if item.verified_by_vet_id else None
        ),
        "verified_at": item.verified_at.isoformat() if item.verified_at else None,
        "version": item.version,
    }


def _declaration_snapshot(item: DrugDeclaration) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "farm_id": str(item.farm_id),
        "intervention_id": (
            str(item.intervention_id) if item.intervention_id else None
        ),
        "declaration_type": item.declaration_type,
        "drug_name": item.drug_name,
        "withdrawal_days": item.withdrawal_days,
        "declared_by_user_id": str(item.declared_by_user_id),
        "declared_at": item.declared_at.isoformat(),
        "verification_status": item.verification_status,
        "verified_by_user_id": (
            str(item.verified_by_user_id) if item.verified_by_user_id else None
        ),
        "verified_at": item.verified_at.isoformat() if item.verified_at else None,
    }


def create_intervention(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    payload: InterventionCreate,
    request_id: str,
) -> InterventionLog:
    """Record a performed intervention on `animal.current_farm_id` (always `not_verified`)."""
    now = datetime.now(timezone.utc)
    if payload.occurred_at > now + _FUTURE_SKEW:
        raise UnprocessableError("occurred_at cannot be in the future.")

    try:
        animal = animals_repo.get_animal_by_id_for_update(db, animal_id)
        if animal is None:
            raise NotFoundError("Animal not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, animal.current_farm_id, allowed_roles=_WRITE_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Animal not found.") from exc

        if animal.dob is not None and payload.occurred_at.date() < animal.dob:
            raise UnprocessableError(
                "occurred_at cannot precede the animal's date of birth."
            )
        if (
            animal.status == "deceased"
            and animal.deceased_at is not None
            and payload.occurred_at > animal.deceased_at
        ):
            raise ConflictError(
                "Cannot record an intervention after the animal's death timestamp."
            )

        practitioner_id = payload.practitioner_user_id or actor.id
        if practitioner_id != actor.id:
            prac_membership = identity_repo.get_farm_membership(
                db, practitioner_id, farm.id
            )
            if prac_membership is None or prac_membership.status != "active":
                raise UnprocessableError(
                    "practitioner_user_id must be an active member of this farm."
                )

        if payload.reproductive_event_id is not None:
            event = repro_repo.get_reproductive_event_by_id(
                db, payload.reproductive_event_id
            )
            if (
                event is None
                or event.animal_id != animal.id
                or event.farm_id != farm.id
            ):
                raise NotFoundError(
                    "Reproductive event not found for this animal on this farm."
                )

        if payload.recovery_case_id is not None:
            case = recovery_repo.get_recovery_case_by_id(db, payload.recovery_case_id)
            if case is None or case.animal_id != animal.id or case.farm_id != farm.id:
                raise NotFoundError(
                    "Recovery case not found for this animal on this farm."
                )

        if payload.prescription_file_id is not None:
            media = media_repo.get_active_media_file_for_farm(
                db, payload.prescription_file_id, farm.id
            )
            if media is None:
                raise NotFoundError("Prescription media file not found on this farm.")

        item = InterventionLog(
            animal_id=animal.id,
            farm_id=farm.id,
            reproductive_event_id=payload.reproductive_event_id,
            recovery_case_id=payload.recovery_case_id,
            intervention_type=payload.intervention_type,
            clinical_reason=payload.clinical_reason,
            practitioner_user_id=practitioner_id,
            practitioner_reg_no=payload.practitioner_reg_no,
            pre_condition=payload.pre_condition,
            outcome=payload.outcome,
            prescription_file_id=payload.prescription_file_id,
            occurred_at=payload.occurred_at,
            recorded_by_user_id=actor.id,
            vet_verification_status="not_verified",
            version=1,
        )
        db.add(item)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="intervention_log",
            entity_id=item.id,
            action="create",
            old_value=None,
            new_value=_intervention_snapshot(item),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(item)
    return item


def list_interventions_for_actor(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    limit: int,
    offset: int,
) -> tuple[list[InterventionLog], int]:
    """List intervention logs scoped strictly to `animal.current_farm_id` (Option A)."""
    animal = animals_repo.get_animal_by_id(db, animal_id)
    if animal is None:
        raise NotFoundError("Animal not found.")
    try:
        require_active_farm_member(db, actor, animal.current_farm_id)
    except NotFoundError as exc:
        raise NotFoundError("Animal not found.") from exc

    return interventions_repo.list_interventions_for_animal_and_farm(
        db,
        animal.id,
        animal.current_farm_id,
        limit=limit,
        offset=offset,
    )


def verify_intervention(
    db: Session,
    *,
    actor: User,
    intervention_id: uuid.UUID,
    payload: InterventionVerificationRequest,
    request_id: str,
) -> InterventionLog:
    """Vet-only verification/flagging of an intervention log on its `farm_id`."""
    try:
        item = interventions_repo.get_intervention_by_id_for_update(db, intervention_id)
        if item is None:
            raise NotFoundError("Intervention log not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, item.farm_id, allowed_roles=_VET_ONLY_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Intervention log not found.") from exc

        if item.version != payload.version:
            raise ConflictError(
                "Intervention log was modified by another request. Refresh and retry."
            )
        if item.vet_verification_status == "verified":
            raise ConflictError("Intervention log has already been verified.")

        old_snapshot = _intervention_snapshot(item)
        item.vet_verification_status = payload.vet_verification_status
        item.verified_by_vet_id = actor.id
        item.verified_at = datetime.now(timezone.utc)
        item.version += 1
        new_snapshot = _intervention_snapshot(item)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="intervention_log",
            entity_id=item.id,
            action="verify",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(item)
    return item


def create_drug_declaration(
    db: Session,
    *,
    actor: User,
    farm: Farm,
    actor_membership: FarmMembership,
    payload: DrugDeclarationCreate,
    request_id: str,
) -> DrugDeclaration:
    """Create a farmer- or clinician-declared drug record (`not_verified` by default)."""
    now = datetime.now(timezone.utc)
    declared_at = payload.declared_at or now
    if declared_at > now + _FUTURE_SKEW:
        raise UnprocessableError("declared_at cannot be in the future.")

    if payload.intervention_id is not None:
        intervention = interventions_repo.get_intervention_by_id(
            db, payload.intervention_id
        )
        if intervention is None or intervention.farm_id != farm.id:
            raise NotFoundError("Intervention log not found on this farm.")

    item = DrugDeclaration(
        farm_id=farm.id,
        intervention_id=payload.intervention_id,
        declaration_type=payload.declaration_type,
        drug_name=payload.drug_name,
        dose_text=payload.dose_text,
        route_text=payload.route_text,
        withdrawal_days=payload.withdrawal_days,
        statement_text=payload.statement_text,
        declared_by_user_id=actor.id,
        declared_at=declared_at,
        verification_status="not_verified",
    )
    try:
        db.add(item)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="drug_declaration",
            entity_id=item.id,
            action="create",
            old_value=None,
            new_value=_declaration_snapshot(item),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(item)
    return item


def verify_drug_declaration(
    db: Session,
    *,
    actor: User,
    declaration_id: uuid.UUID,
    payload: DrugDeclarationVerificationRequest,
    request_id: str,
) -> DrugDeclaration:
    """Vet-only verification/flagging of a drug declaration on its `farm_id`."""
    try:
        item = interventions_repo.get_drug_declaration_by_id_for_update(
            db, declaration_id
        )
        if item is None:
            raise NotFoundError("Drug declaration not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, item.farm_id, allowed_roles=_VET_ONLY_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Drug declaration not found.") from exc

        if item.verification_status == "verified":
            raise ConflictError("Drug declaration has already been verified.")

        old_snapshot = _declaration_snapshot(item)
        item.verification_status = payload.verification_status
        item.verified_by_user_id = actor.id
        item.verified_at = datetime.now(timezone.utc)
        new_snapshot = _declaration_snapshot(item)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="drug_declaration",
            entity_id=item.id,
            action="verify",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(item)
    return item
