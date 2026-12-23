"""Business logic for complication categories, reproductive events, and complications.

Policy & data-integrity invariants:
- `reproductive_events.farm_id` is snapshotted server-side from
  `animal.current_farm_id` and is immutable thereafter.
- `complications.farm_id` is derived server-side from `reproductive_event.farm_id`
  and reinforced by composite FK `(reproductive_event_id, farm_id)`.
- Verification of reproductive events and complications requires active
  `veterinarian` membership on the record's `farm_id` (no `platform_admin` bypass).
- No arbitrary 180-day calving interval is enforced; only valid chronology,
  birth/death boundaries, and biological consistency are enforced.
- Every sensitive mutation stages an immutable `AuditLog` in the same DB
  transaction.
"""

from datetime import datetime, timedelta, timezone
from typing import Any
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.identity import User
from app.models.reproduction import (
    Complication,
    ComplicationCategory,
    ReproductiveEvent,
)
from app.repositories import animals as animals_repo
from app.repositories import reproduction as repro_repo
from app.schemas.reproduction import (
    ComplicationCategoryCreate,
    ComplicationCategoryUpdate,
    ComplicationCreate,
    ComplicationVerificationRequest,
    ReproductiveEventCreate,
    ReproductiveEventResponse,
    ReproductiveEventVerificationRequest,
)
from app.services import idempotency as idempotency_svc
from app.services.animals import require_active_farm_member
from app.services.audit import record_audit_event
from app.services.exceptions import (
    ConflictError,
    NotFoundError,
    UnprocessableError,
)

_FUTURE_SKEW = timedelta(minutes=5)
_REPRO_WRITE_ROLES: frozenset[str] = frozenset({"owner", "farmer", "veterinarian"})
_VET_ONLY_ROLES: frozenset[str] = frozenset({"veterinarian"})


def _category_snapshot(category: ComplicationCategory) -> dict[str, Any]:
    return {
        "id": str(category.id),
        "code": category.code,
        "label": category.label,
        "group_name": category.group_name,
        "description": category.description,
        "is_vet_approved": category.is_vet_approved,
        "approved_by_user_id": (
            str(category.approved_by_user_id) if category.approved_by_user_id else None
        ),
        "approved_at": (
            category.approved_at.isoformat() if category.approved_at else None
        ),
        "is_active": category.is_active,
    }


def _event_snapshot(event: ReproductiveEvent) -> dict[str, Any]:
    return {
        "id": str(event.id),
        "animal_id": str(event.animal_id),
        "farm_id": str(event.farm_id),
        "event_type": event.event_type,
        "occurred_at": event.occurred_at.isoformat(),
        "vet_verification_status": event.vet_verification_status,
        "verified_by_vet_id": (
            str(event.verified_by_vet_id) if event.verified_by_vet_id else None
        ),
        "verified_at": event.verified_at.isoformat() if event.verified_at else None,
        "version": event.version,
    }


def _complication_snapshot(complication: Complication) -> dict[str, Any]:
    return {
        "id": str(complication.id),
        "reproductive_event_id": str(complication.reproductive_event_id),
        "farm_id": str(complication.farm_id),
        "category_id": str(complication.category_id),
        "severity": complication.severity,
        "vet_approved_category": complication.vet_approved_category,
        "verified_by_vet_id": (
            str(complication.verified_by_vet_id)
            if complication.verified_by_vet_id
            else None
        ),
        "verified_at": (
            complication.verified_at.isoformat() if complication.verified_at else None
        ),
    }


def create_complication_category(
    db: Session,
    *,
    actor: User,
    payload: ComplicationCategoryCreate,
    request_id: str,
) -> ComplicationCategory:
    """Create a complication category (`platform_admin` enforced at router)."""
    if repro_repo.get_complication_category_by_code(db, payload.code) is not None:
        raise ConflictError("A complication category with this code already exists.")

    category = ComplicationCategory(
        code=payload.code,
        label=payload.label,
        group_name=payload.group_name,
        description=payload.description,
        is_vet_approved=False,
        is_active=True,
    )
    try:
        db.add(category)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot="platform_admin",
            entity_type="complication_category",
            entity_id=category.id,
            action="create",
            old_value=None,
            new_value=_category_snapshot(category),
            request_id=request_id,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A complication category with this code already exists."
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(category)
    return category


def update_complication_category(
    db: Session,
    *,
    actor: User,
    category_id: uuid.UUID,
    payload: ComplicationCategoryUpdate,
    request_id: str,
) -> ComplicationCategory:
    """Update non-clinical metadata for a complication category (`platform_admin` only).

    Clinical approval fields (`is_vet_approved`, `approved_by_user_id`,
    `approved_at`) are immutable through administrative category management.
    """
    category = repro_repo.get_complication_category_by_id(db, category_id)
    if category is None:
        raise NotFoundError("Complication category not found.")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return category

    old_snapshot = _category_snapshot(category)
    for field, value in updates.items():
        setattr(category, field, value)

    new_snapshot = _category_snapshot(category)
    if new_snapshot == old_snapshot:
        return category

    try:
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot="platform_admin",
            entity_type="complication_category",
            entity_id=category.id,
            action="update",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(category)
    return category


def create_reproductive_event(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    payload: ReproductiveEventCreate,
    request_id: str,
    idempotency: idempotency_svc.IdempotencyRequest | None = None,
) -> ReproductiveEvent:
    """Record a reproductive event permanently linked to the animal and current farm."""
    now = datetime.now(timezone.utc)
    if payload.occurred_at > now + _FUTURE_SKEW:
        raise UnprocessableError("Event timestamp cannot be in the future.")

    try:
        idem_begin = None
        if idempotency is not None:
            idem_begin = idempotency_svc.begin_idempotent_request(
                db, actor=actor, request=idempotency
            )
            if idem_begin.replay_body is not None:
                replay_animal = animals_repo.get_animal_by_id(db, animal_id)
                if replay_animal is None:
                    raise NotFoundError("Animal not found.")
                replay_farm_id = (
                    idem_begin.record.farm_id
                    if idem_begin.record is not None
                    else None
                ) or replay_animal.current_farm_id
                try:
                    require_active_farm_member(
                        db,
                        actor,
                        replay_farm_id,
                        allowed_roles=_REPRO_WRITE_ROLES,
                    )
                except NotFoundError as exc:
                    raise NotFoundError("Animal not found.") from exc
                raise idempotency_svc.IdempotentReplay(
                    idem_begin.replay_status, idem_begin.replay_body
                )

        animal = animals_repo.get_animal_by_id_for_update(db, animal_id)
        if animal is None:
            raise NotFoundError("Animal not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, animal.current_farm_id, allowed_roles=_REPRO_WRITE_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Animal not found.") from exc

        if animal.sex == "male":
            raise UnprocessableError(
                "Reproductive events cannot be recorded for male animals."
            )
        if animal.dob is not None and payload.occurred_at.date() < animal.dob:
            raise UnprocessableError(
                "Event timestamp cannot precede the animal's date of birth."
            )
        if (
            animal.status == "deceased"
            and animal.deceased_at is not None
            and payload.occurred_at > animal.deceased_at
        ):
            raise ConflictError(
                "Cannot record a reproductive event after the animal's death timestamp."
            )

        event = ReproductiveEvent(
            animal_id=animal.id,
            farm_id=farm.id,
            event_type=payload.event_type,
            occurred_at=payload.occurred_at,
            notes=payload.notes,
            created_by_user_id=actor.id,
            vet_verification_status="not_verified",
            version=1,
        )
        db.add(event)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="reproductive_event",
            entity_id=event.id,
            action="create",
            old_value=None,
            new_value=_event_snapshot(event),
            request_id=request_id,
        )
        if idem_begin is not None and idem_begin.record is not None:
            idempotency_svc.complete_idempotency_record(
                db,
                idem_begin.record,
                response_status=201,
                response_body=ReproductiveEventResponse.model_validate(
                    event
                ).model_dump(mode="json"),
                resource_type="reproductive_event",
                resource_id=event.id,
                farm_id=farm.id,
            )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(event)
    return event


def get_reproductive_event_for_actor(
    db: Session,
    *,
    actor: User,
    event_id: uuid.UUID,
) -> ReproductiveEvent:
    """Return a reproductive event scoped strictly to `event.farm_id` (Option A)."""
    event = repro_repo.get_reproductive_event_by_id(db, event_id)
    if event is None:
        raise NotFoundError("Reproductive event not found.")
    try:
        require_active_farm_member(db, actor, event.farm_id)
    except NotFoundError as exc:
        raise NotFoundError("Reproductive event not found.") from exc
    return event


def list_reproductive_events_for_actor(
    db: Session,
    *,
    actor: User,
    animal_id: uuid.UUID,
    limit: int,
    offset: int,
) -> tuple[list[ReproductiveEvent], int]:
    """List reproductive events for `animal_id` on its current farm only (Option A)."""
    animal = animals_repo.get_animal_by_id(db, animal_id)
    if animal is None:
        raise NotFoundError("Animal not found.")
    try:
        require_active_farm_member(db, actor, animal.current_farm_id)
    except NotFoundError as exc:
        raise NotFoundError("Animal not found.") from exc

    return repro_repo.list_reproductive_events_for_animal_and_farm(
        db,
        animal.id,
        animal.current_farm_id,
        limit=limit,
        offset=offset,
    )


def verify_reproductive_event(
    db: Session,
    *,
    actor: User,
    event_id: uuid.UUID,
    payload: ReproductiveEventVerificationRequest,
    request_id: str,
) -> ReproductiveEvent:
    """Vet-only verification/flagging of a reproductive event on its `farm_id`."""
    try:
        event = repro_repo.get_reproductive_event_by_id_for_update(db, event_id)
        if event is None:
            raise NotFoundError("Reproductive event not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, event.farm_id, allowed_roles=_VET_ONLY_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Reproductive event not found.") from exc

        if event.version != payload.version:
            raise ConflictError(
                "Reproductive event was modified by another request. Refresh and retry."
            )
        if event.vet_verification_status == "verified":
            raise ConflictError("Reproductive event has already been verified.")

        old_snapshot = _event_snapshot(event)
        event.vet_verification_status = payload.vet_verification_status
        event.verified_by_vet_id = actor.id
        event.verified_at = datetime.now(timezone.utc)
        event.verification_note = payload.verification_note
        event.version += 1
        new_snapshot = _event_snapshot(event)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="reproductive_event",
            entity_id=event.id,
            action="verify",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(event)
    return event


def create_complication(
    db: Session,
    *,
    actor: User,
    event_id: uuid.UUID,
    payload: ComplicationCreate,
    request_id: str,
) -> Complication:
    """Record a complication linked to a reproductive event on the same farm."""
    event = repro_repo.get_reproductive_event_by_id(db, event_id)
    if event is None:
        raise NotFoundError("Reproductive event not found.")

    try:
        farm, membership = require_active_farm_member(
            db, actor, event.farm_id, allowed_roles=_REPRO_WRITE_ROLES
        )
    except NotFoundError as exc:
        raise NotFoundError("Reproductive event not found.") from exc

    category = repro_repo.get_active_complication_category_by_id(db, payload.category_id)
    if category is None:
        raise NotFoundError("Complication category not found or inactive.")

    complication = Complication(
        reproductive_event_id=event.id,
        farm_id=event.farm_id,
        category_id=category.id,
        severity=payload.severity,
        description=payload.description,
        vet_approved_category=False,
    )
    try:
        db.add(complication)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="complication",
            entity_id=complication.id,
            action="create",
            old_value=None,
            new_value=_complication_snapshot(complication),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(complication)
    return complication


def list_complications_for_actor(
    db: Session,
    *,
    actor: User,
    event_id: uuid.UUID,
) -> list[Complication]:
    """List complications linked to an accessible reproductive event."""
    event = get_reproductive_event_for_actor(db, actor=actor, event_id=event_id)
    return repro_repo.list_complications_for_event_and_farm(db, event.id, event.farm_id)


def verify_complication(
    db: Session,
    *,
    actor: User,
    complication_id: uuid.UUID,
    payload: ComplicationVerificationRequest,
    request_id: str,
) -> Complication:
    """Vet-only approval/verification of a complication's controlled category."""
    try:
        complication = repro_repo.get_complication_by_id_for_update(db, complication_id)
        if complication is None:
            raise NotFoundError("Complication not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, complication.farm_id, allowed_roles=_VET_ONLY_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Complication not found.") from exc

        old_snapshot = _complication_snapshot(complication)
        complication.vet_approved_category = payload.vet_approved_category
        if payload.vet_approved_category:
            complication.verified_by_vet_id = actor.id
            complication.verified_at = datetime.now(timezone.utc)
        else:
            complication.verified_by_vet_id = None
            complication.verified_at = None
        new_snapshot = _complication_snapshot(complication)

        if new_snapshot == old_snapshot:
            db.rollback()
            return complication

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="complication",
            entity_id=complication.id,
            action="verify",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(complication)
    return complication
