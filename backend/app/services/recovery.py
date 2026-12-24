"""Business logic for recovery cases, follow-ups, and DB-backed reminders (Step 3).

Strict invariants:
- No implicit `platform_admin` bypass on any farm-scoped or clinical action.
- Non-members, inactive memberships, and cross-farm IDs receive `404`.
- `recovery_cases.linked_event_id` is NOT NULL (Decision 2).
- `followups.status` includes explicit auditable `'cancelled'` (Decision 1).
- Overdue detection and reminder acknowledgement never declare clinical recovery
  or mark follow-ups completed (Decision 5).
- Creator/scheduler identity is recorded transactionally in `audit_logs` (Decision 6).
- Consistent lock order extending Steps 1–2:
  `Farm -> Cooperative -> Animal -> AnimalTransfer -> ReproductiveEvent ->
   Complication -> RecoveryCase -> Followup -> InterventionLog ->
   DrugDeclaration -> ReminderJob`.
"""

from datetime import datetime, timedelta, timezone
from typing import Any
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.identity import Farm, FarmMembership, User
from app.models.recovery import Followup, RecoveryCase, ReminderJob
from app.repositories import identity as identity_repo
from app.repositories import media as media_repo
from app.repositories import recovery as recovery_repo
from app.repositories import reproduction as repro_repo
from app.schemas.recovery import (
    FollowupCancelRequest,
    FollowupCompleteRequest,
    FollowupCreate,
    FollowupResponse,
    FollowupVerificationRequest,
    OverdueSyncResponse,
    RecoveryCaseCloseRequest,
    RecoveryCaseCreate,
    RecoveryCaseUpdate,
)
from app.services import idempotency as idempotency_svc
from app.services.animals import require_active_farm_member
from app.services.audit import record_audit_event
from app.services.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)

_FUTURE_SKEW = timedelta(minutes=5)
_WRITE_ROLES: frozenset[str] = frozenset({"owner", "farmer", "veterinarian"})
_VET_ONLY_ROLES: frozenset[str] = frozenset({"veterinarian"})


def _case_snapshot(case: RecoveryCase) -> dict[str, Any]:
    return {
        "id": str(case.id),
        "animal_id": str(case.animal_id),
        "farm_id": str(case.farm_id),
        "linked_event_id": str(case.linked_event_id),
        "opened_at": case.opened_at.isoformat(),
        "due_date": case.due_date.isoformat() if case.due_date else None,
        "status": case.status,
        "assigned_vet_id": str(case.assigned_vet_id) if case.assigned_vet_id else None,
        "closed_at": case.closed_at.isoformat() if case.closed_at else None,
        "closed_by_vet_id": (
            str(case.closed_by_vet_id) if case.closed_by_vet_id else None
        ),
        "version": case.version,
    }


def _followup_snapshot(followup: Followup) -> dict[str, Any]:
    return {
        "id": str(followup.id),
        "recovery_case_id": str(followup.recovery_case_id),
        "farm_id": str(followup.farm_id),
        "due_at": followup.due_at.isoformat(),
        "completed_at": (
            followup.completed_at.isoformat() if followup.completed_at else None
        ),
        "status": followup.status,
        "performed_by_user_id": (
            str(followup.performed_by_user_id)
            if followup.performed_by_user_id
            else None
        ),
        "verified_by_vet_id": (
            str(followup.verified_by_vet_id) if followup.verified_by_vet_id else None
        ),
        "verified_at": (
            followup.verified_at.isoformat() if followup.verified_at else None
        ),
        "evidence_file_id": (
            str(followup.evidence_file_id) if followup.evidence_file_id else None
        ),
        "version": followup.version,
    }


def _reminder_snapshot(reminder: ReminderJob) -> dict[str, Any]:
    return {
        "id": str(reminder.id),
        "recovery_case_id": str(reminder.recovery_case_id),
        "followup_id": str(reminder.followup_id) if reminder.followup_id else None,
        "farm_id": str(reminder.farm_id),
        "recipient_user_id": str(reminder.recipient_user_id),
        "reminder_type": reminder.reminder_type,
        "scheduled_for": reminder.scheduled_for.isoformat(),
        "idempotency_key": reminder.idempotency_key,
        "status": reminder.status,
    }


def _cancel_pending_reminders_for_followup(
    db: Session,
    *,
    followup: Followup,
    actor: User,
    membership: FarmMembership,
    farm: Farm,
    request_id: str,
) -> None:
    """Cancel pending reminder jobs for a follow-up inside the caller's transaction.

    Only `'pending'` jobs are cancellable; dispatched/acknowledged/cancelled/failed
    jobs are terminal for Phase 1 and left untouched. Each cancellation is audited.
    """
    reminders = recovery_repo.list_pending_reminder_jobs_for_followup(
        db, followup.id, for_update=True
    )
    cancelled: list[tuple[dict[str, Any], ReminderJob]] = []
    for reminder in reminders:
        old_snapshot = _reminder_snapshot(reminder)
        reminder.status = "cancelled"
        cancelled.append((old_snapshot, reminder))
    if not cancelled:
        return
    db.flush()
    for old_snapshot, reminder in cancelled:
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="reminder_job",
            entity_id=reminder.id,
            action="cancel",
            old_value=old_snapshot,
            new_value=_reminder_snapshot(reminder),
            request_id=request_id,
        )


def _validate_assigned_vet(
    db: Session,
    *,
    farm_id: uuid.UUID,
    assigned_vet_id: uuid.UUID | None,
) -> None:
    if assigned_vet_id is None:
        return
    vet_membership = identity_repo.get_farm_membership(db, assigned_vet_id, farm_id)
    if (
        vet_membership is None
        or vet_membership.status != "active"
        or vet_membership.membership_role != "veterinarian"
    ):
        raise UnprocessableError(
            "assigned_vet_id must be an active veterinarian on this farm."
        )


def open_recovery_case(
    db: Session,
    *,
    actor: User,
    event_id: uuid.UUID,
    payload: RecoveryCaseCreate,
    request_id: str,
) -> RecoveryCase:
    """Open a recovery case tied strictly to an existing reproductive event."""
    now = datetime.now(timezone.utc)
    opened_at = payload.opened_at or now
    if opened_at > now + _FUTURE_SKEW:
        raise UnprocessableError("opened_at cannot be in the future.")
    if payload.due_date < opened_at.date():
        raise UnprocessableError("due_date cannot precede opened_at date.")

    event = repro_repo.get_reproductive_event_by_id(db, event_id)
    if event is None:
        raise NotFoundError("Reproductive event not found.")

    try:
        farm, membership = require_active_farm_member(
            db, actor, event.farm_id, allowed_roles=_WRITE_ROLES
        )
    except NotFoundError as exc:
        raise NotFoundError("Reproductive event not found.") from exc

    _validate_assigned_vet(
        db, farm_id=farm.id, assigned_vet_id=payload.assigned_vet_id
    )

    case = RecoveryCase(
        animal_id=event.animal_id,
        farm_id=event.farm_id,
        linked_event_id=event.id,
        opened_at=opened_at,
        due_date=payload.due_date,
        status="planned",
        assigned_vet_id=payload.assigned_vet_id,
        version=1,
    )
    try:
        db.add(case)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="recovery_case",
            entity_id=case.id,
            action="create",
            old_value=None,
            new_value=_case_snapshot(case),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(case)
    return case


def get_recovery_case_for_actor(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
) -> tuple[RecoveryCase, Farm, FarmMembership]:
    """Return a recovery case strictly scoped to active members of `case.farm_id`."""
    case = recovery_repo.get_recovery_case_by_id(db, case_id)
    if case is None:
        raise NotFoundError("Recovery case not found.")
    try:
        farm, membership = require_active_farm_member(db, actor, case.farm_id)
    except NotFoundError as exc:
        raise NotFoundError("Recovery case not found.") from exc
    return case, farm, membership


def update_recovery_case(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    payload: RecoveryCaseUpdate,
    request_id: str,
) -> RecoveryCase:
    """Update non-closure recovery case metadata with optimistic locking."""
    try:
        case = recovery_repo.get_recovery_case_by_id_for_update(db, case_id)
        if case is None:
            raise NotFoundError("Recovery case not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, case.farm_id, allowed_roles=_WRITE_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Recovery case not found.") from exc

        if case.version != payload.version:
            raise ConflictError(
                "Recovery case was modified by another request. Refresh and retry."
            )
        if case.status == "completed":
            raise ConflictError("Completed recovery cases cannot be modified.")

        updates = payload.model_dump(exclude_unset=True, exclude={"version"})
        if not updates:
            db.rollback()
            return case

        if case.status == "overdue" and "status" in updates:
            raise ConflictError(
                "Overdue recovery cases cannot change status through routine "
                "updates; only veterinarian closure can resolve them."
            )

        if "assigned_vet_id" in updates:
            _validate_assigned_vet(
                db, farm_id=farm.id, assigned_vet_id=updates["assigned_vet_id"]
            )
        if "due_date" in updates and updates["due_date"] is not None:
            if updates["due_date"] < case.opened_at.date():
                raise UnprocessableError("due_date cannot precede opened_at date.")

        target_status = updates.get("status", case.status)
        target_due_date = updates.get("due_date", case.due_date)
        if target_status == "planned" and target_due_date is None:
            raise UnprocessableError("due_date is required when status is 'planned'.")

        old_snapshot = _case_snapshot(case)
        for field, value in updates.items():
            setattr(case, field, value)
        case.version += 1
        new_snapshot = _case_snapshot(case)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="recovery_case",
            entity_id=case.id,
            action="update",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(case)
    return case


def close_recovery_case(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    payload: RecoveryCaseCloseRequest,
    request_id: str,
) -> RecoveryCase:
    """Vet-only closure transitioning recovery case to `'completed'`."""
    try:
        case = recovery_repo.get_recovery_case_by_id_for_update(db, case_id)
        if case is None:
            raise NotFoundError("Recovery case not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, case.farm_id, allowed_roles=_VET_ONLY_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Recovery case not found.") from exc

        if case.version != payload.version:
            raise ConflictError(
                "Recovery case was modified by another request. Refresh and retry."
            )
        if case.status == "completed":
            raise ConflictError("Recovery case has already been closed.")

        now = datetime.now(timezone.utc)
        closed_at = max(now, case.opened_at)
        old_snapshot = _case_snapshot(case)
        case.status = "completed"
        case.closed_at = closed_at
        case.closed_by_vet_id = actor.id
        case.closure_note = payload.closure_note
        case.version += 1
        new_snapshot = _case_snapshot(case)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="recovery_case",
            entity_id=case.id,
            action="close",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(case)
    return case


def schedule_followup(
    db: Session,
    *,
    actor: User,
    case_id: uuid.UUID,
    payload: FollowupCreate,
    request_id: str,
    idempotency: idempotency_svc.IdempotencyRequest | None = None,
) -> Followup:
    """Schedule a follow-up check and optionally create a DB-backed reminder job."""
    try:
        idem_begin = None
        if idempotency is not None:
            idem_begin = idempotency_svc.begin_idempotent_request(
                db, actor=actor, request=idempotency
            )
            if idem_begin.replay_body is not None:
                replay_case = recovery_repo.get_recovery_case_by_id(
                    db, case_id
                )
                if replay_case is None:
                    raise NotFoundError("Recovery case not found.")
                replay_farm_id = (
                    idem_begin.record.farm_id
                    if idem_begin.record is not None
                    else None
                ) or replay_case.farm_id
                try:
                    require_active_farm_member(
                        db,
                        actor,
                        replay_farm_id,
                        allowed_roles=_WRITE_ROLES,
                    )
                except NotFoundError as exc:
                    raise NotFoundError("Recovery case not found.") from exc
                raise idempotency_svc.IdempotentReplay(
                    idem_begin.replay_status, idem_begin.replay_body
                )

        case = recovery_repo.get_recovery_case_by_id_for_update(db, case_id)
        if case is None:
            raise NotFoundError("Recovery case not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, case.farm_id, allowed_roles=_WRITE_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Recovery case not found.") from exc

        if case.status == "completed":
            raise ConflictError(
                "Cannot schedule a new follow-up on a closed recovery case."
            )
        if payload.due_at < case.opened_at:
            raise UnprocessableError(
                "Follow-up due_at cannot precede recovery case opened_at."
            )

        recipient_id = payload.reminder_recipient_user_id
        if recipient_id is not None:
            recipient_membership = identity_repo.get_farm_membership(
                db, recipient_id, farm.id
            )
            if recipient_membership is None or recipient_membership.status != "active":
                raise UnprocessableError(
                    "reminder_recipient_user_id must be an active member of this farm."
                )

        followup = Followup(
            recovery_case_id=case.id,
            farm_id=farm.id,
            due_at=payload.due_at,
            status="planned",
            notes=payload.notes,
            version=1,
        )
        db.add(followup)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="followup",
            entity_id=followup.id,
            action="schedule",
            old_value=None,
            new_value=_followup_snapshot(followup),
            request_id=request_id,
        )

        if recipient_id is not None:
            reminder = ReminderJob(
                recovery_case_id=case.id,
                followup_id=followup.id,
                farm_id=farm.id,
                recipient_user_id=recipient_id,
                reminder_type="upcoming_due",
                scheduled_for=payload.due_at,
                idempotency_key=f"upcoming_due:{followup.id}:{recipient_id}",
                status="pending",
                attempt_count=0,
            )
            db.add(reminder)
            db.flush()
            record_audit_event(
                db,
                actor_user_id=actor.id,
                actor_role_snapshot=membership.membership_role,
                farm_id=farm.id,
                cooperative_id=farm.cooperative_id,
                entity_type="reminder_job",
                entity_id=reminder.id,
                action="create",
                old_value=None,
                new_value=_reminder_snapshot(reminder),
                request_id=request_id,
            )

        if idem_begin is not None and idem_begin.record is not None:
            idempotency_svc.complete_idempotency_record(
                db,
                idem_begin.record,
                response_status=201,
                response_body=FollowupResponse.model_validate(
                    followup
                ).model_dump(mode="json"),
                resource_type="followup",
                resource_id=followup.id,
                farm_id=farm.id,
            )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Duplicate reminder job idempotency key.") from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(followup)
    return followup


def complete_followup(
    db: Session,
    *,
    actor: User,
    followup_id: uuid.UUID,
    payload: FollowupCompleteRequest,
    request_id: str,
) -> Followup:
    """Record a completed follow-up check (never closes the parent recovery case)."""
    now = datetime.now(timezone.utc)
    completed_at = payload.completed_at or now
    if completed_at > now + _FUTURE_SKEW:
        raise UnprocessableError("completed_at cannot be in the future.")

    try:
        followup = recovery_repo.get_followup_by_id_for_update(db, followup_id)
        if followup is None:
            raise NotFoundError("Follow-up not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, followup.farm_id, allowed_roles=_WRITE_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Follow-up not found.") from exc

        if followup.version != payload.version:
            raise ConflictError(
                "Follow-up was modified by another request. Refresh and retry."
            )
        if followup.status == "cancelled":
            raise ConflictError("Cancelled follow-ups cannot be completed.")
        if followup.status == "completed":
            raise ConflictError("Follow-up has already been completed.")

        if payload.evidence_file_id is not None:
            media = media_repo.get_active_media_file_for_farm(
                db, payload.evidence_file_id, farm.id
            )
            if media is None:
                raise NotFoundError("Evidence media file not found on this farm.")

        case = recovery_repo.get_recovery_case_by_id(db, followup.recovery_case_id)
        if case is not None and completed_at < case.opened_at:
            raise UnprocessableError(
                "completed_at cannot precede the recovery case's opened_at."
            )

        old_snapshot = _followup_snapshot(followup)
        followup.status = "completed"
        followup.completed_at = completed_at
        followup.performed_by_user_id = actor.id
        if payload.notes is not None:
            followup.notes = payload.notes
        if payload.evidence_file_id is not None:
            followup.evidence_file_id = payload.evidence_file_id
        followup.version += 1
        new_snapshot = _followup_snapshot(followup)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="followup",
            entity_id=followup.id,
            action="complete",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        _cancel_pending_reminders_for_followup(
            db,
            followup=followup,
            actor=actor,
            membership=membership,
            farm=farm,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(followup)
    return followup


def cancel_followup(
    db: Session,
    *,
    actor: User,
    followup_id: uuid.UUID,
    payload: FollowupCancelRequest,
    request_id: str,
) -> Followup:
    """Explicit auditable cancellation (Decision 1; never treated as completion)."""
    try:
        followup = recovery_repo.get_followup_by_id_for_update(db, followup_id)
        if followup is None:
            raise NotFoundError("Follow-up not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, followup.farm_id, allowed_roles=_WRITE_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Follow-up not found.") from exc

        if followup.version != payload.version:
            raise ConflictError(
                "Follow-up was modified by another request. Refresh and retry."
            )
        if followup.status == "completed":
            raise ConflictError("Completed follow-ups cannot be cancelled.")
        if followup.status == "cancelled":
            raise ConflictError("Follow-up has already been cancelled.")

        old_snapshot = _followup_snapshot(followup)
        followup.status = "cancelled"
        if payload.reason is not None:
            followup.notes = payload.reason
        followup.version += 1
        new_snapshot = _followup_snapshot(followup)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="followup",
            entity_id=followup.id,
            action="cancel",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        _cancel_pending_reminders_for_followup(
            db,
            followup=followup,
            actor=actor,
            membership=membership,
            farm=farm,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(followup)
    return followup


def verify_followup(
    db: Session,
    *,
    actor: User,
    followup_id: uuid.UUID,
    payload: FollowupVerificationRequest,
    request_id: str,
) -> Followup:
    """Vet-only verification of a completed follow-up on its `farm_id`."""
    try:
        followup = recovery_repo.get_followup_by_id_for_update(db, followup_id)
        if followup is None:
            raise NotFoundError("Follow-up not found.")

        try:
            farm, membership = require_active_farm_member(
                db, actor, followup.farm_id, allowed_roles=_VET_ONLY_ROLES
            )
        except NotFoundError as exc:
            raise NotFoundError("Follow-up not found.") from exc

        if followup.version != payload.version:
            raise ConflictError(
                "Follow-up was modified by another request. Refresh and retry."
            )
        if followup.status != "completed":
            raise ConflictError("Only completed follow-ups can be verified.")
        if followup.verified_by_vet_id is not None:
            raise ConflictError("Follow-up has already been verified.")

        old_snapshot = _followup_snapshot(followup)
        followup.verified_by_vet_id = actor.id
        followup.verified_at = datetime.now(timezone.utc)
        if payload.notes is not None:
            followup.notes = payload.notes
        followup.version += 1
        new_snapshot = _followup_snapshot(followup)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="followup",
            entity_id=followup.id,
            action="verify",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(followup)
    return followup


def sync_overdue_for_farm(
    db: Session,
    *,
    actor: User,
    farm: Farm,
    actor_membership: FarmMembership,
    request_id: str,
) -> OverdueSyncResponse:
    """Idempotently mark past-due planned follow-ups/cases overdue and queue reminders.

    Never completes follow-ups and never declares clinical recovery (Decision 5).
    """
    now = datetime.now(timezone.utc)
    today = now.date()
    followups_marked = 0
    cases_marked = 0
    reminders_created = 0

    try:
        # Serialize overdue synchronization per farm in global lock order:
        # Farm -> RecoveryCase -> Followup -> ReminderJob.
        locked_farm = identity_repo.get_active_farm_by_id_for_update(db, farm.id)
        if locked_farm is None:
            raise NotFoundError("Farm not found.")

        overdue_cases = recovery_repo.list_overdue_planned_cases_for_farm(
            db, locked_farm.id, today, for_update=True
        )
        for case in overdue_cases:
            if case.status != "planned":
                continue
            old_case = _case_snapshot(case)
            case.status = "overdue"
            case.version += 1
            db.flush()
            record_audit_event(
                db,
                actor_user_id=actor.id,
                actor_role_snapshot=actor_membership.membership_role,
                farm_id=locked_farm.id,
                cooperative_id=locked_farm.cooperative_id,
                entity_type="recovery_case",
                entity_id=case.id,
                action="mark_overdue",
                old_value=old_case,
                new_value=_case_snapshot(case),
                request_id=request_id,
            )
            cases_marked += 1

        overdue_followups = recovery_repo.list_overdue_planned_followups_for_farm(
            db, locked_farm.id, now, for_update=True
        )
        for followup in overdue_followups:
            if followup.status != "planned":
                continue
            old_followup = _followup_snapshot(followup)
            followup.status = "overdue"
            followup.version += 1
            db.flush()
            record_audit_event(
                db,
                actor_user_id=actor.id,
                actor_role_snapshot=actor_membership.membership_role,
                farm_id=locked_farm.id,
                cooperative_id=locked_farm.cooperative_id,
                entity_type="followup",
                entity_id=followup.id,
                action="mark_overdue",
                old_value=old_followup,
                new_value=_followup_snapshot(followup),
                request_id=request_id,
            )
            followups_marked += 1

            parent_case = recovery_repo.get_recovery_case_by_id(
                db, followup.recovery_case_id
            )
            recipient_id = (
                parent_case.assigned_vet_id
                if parent_case and parent_case.assigned_vet_id
                else actor.id
            )
            idem_key = f"overdue_followup:{followup.id}:{recipient_id}"
            if (
                recovery_repo.get_reminder_job_by_idempotency_key(db, idem_key)
                is None
            ):
                reminder = ReminderJob(
                    recovery_case_id=followup.recovery_case_id,
                    followup_id=followup.id,
                    farm_id=locked_farm.id,
                    recipient_user_id=recipient_id,
                    reminder_type="overdue_followup",
                    scheduled_for=now,
                    idempotency_key=idem_key,
                    status="pending",
                    attempt_count=0,
                )
                try:
                    # Savepoint isolates duplicate idempotency_key conflicts so
                    # the outer PostgreSQL transaction is never left aborted.
                    with db.begin_nested():
                        db.add(reminder)
                        db.flush()
                except IntegrityError:
                    continue

                record_audit_event(
                    db,
                    actor_user_id=actor.id,
                    actor_role_snapshot=actor_membership.membership_role,
                    farm_id=locked_farm.id,
                    cooperative_id=locked_farm.cooperative_id,
                    entity_type="reminder_job",
                    entity_id=reminder.id,
                    action="create",
                    old_value=None,
                    new_value=_reminder_snapshot(reminder),
                    request_id=request_id,
                )
                reminders_created += 1

        db.commit()
    except Exception:
        db.rollback()
        raise

    return OverdueSyncResponse(
        overdue_followups_marked=followups_marked,
        overdue_cases_marked=cases_marked,
        reminders_created=reminders_created,
    )


def acknowledge_reminder(
    db: Session,
    *,
    actor: User,
    reminder_id: uuid.UUID,
    request_id: str,
) -> ReminderJob:
    """Acknowledge a reminder without altering follow-up or case status (Decision 5)."""
    try:
        reminder = recovery_repo.get_reminder_job_by_id_for_update(db, reminder_id)
        if reminder is None:
            raise NotFoundError("Reminder job not found.")

        try:
            farm, membership = require_active_farm_member(db, actor, reminder.farm_id)
        except NotFoundError as exc:
            raise NotFoundError("Reminder job not found.") from exc

        if (
            reminder.recipient_user_id != actor.id
            and membership.membership_role not in {"owner", "veterinarian"}
        ):
            raise ForbiddenError(
                "Only the recipient, farm owner, or veterinarian may acknowledge this reminder."
            )
        if reminder.status == "cancelled":
            raise ConflictError("Cancelled reminders cannot be acknowledged.")
        if reminder.status == "acknowledged":
            raise ConflictError("Reminder has already been acknowledged.")

        old_snapshot = _reminder_snapshot(reminder)
        reminder.status = "acknowledged"
        new_snapshot = _reminder_snapshot(reminder)

        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="reminder_job",
            entity_id=reminder.id,
            action="acknowledge",
            old_value=old_snapshot,
            new_value=new_snapshot,
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(reminder)
    return reminder
