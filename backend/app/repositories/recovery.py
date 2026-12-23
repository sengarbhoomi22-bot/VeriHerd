"""Repository helpers for `recovery_cases`, `followups`, and `reminder_jobs`."""

from datetime import date, datetime
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.recovery import Followup, RecoveryCase, ReminderJob


def _recovery_case_for_update_stmt(case_id: uuid.UUID):
    return select(RecoveryCase).where(RecoveryCase.id == case_id).with_for_update()


def _followup_for_update_stmt(followup_id: uuid.UUID):
    return select(Followup).where(Followup.id == followup_id).with_for_update()


def _reminder_job_for_update_stmt(reminder_id: uuid.UUID):
    return select(ReminderJob).where(ReminderJob.id == reminder_id).with_for_update()


def get_recovery_case_by_id(db: Session, case_id: uuid.UUID) -> RecoveryCase | None:
    """Return a recovery case by UUID, or None."""
    return db.execute(
        select(RecoveryCase).where(RecoveryCase.id == case_id)
    ).scalar_one_or_none()


def get_recovery_case_by_id_for_update(
    db: Session,
    case_id: uuid.UUID,
) -> RecoveryCase | None:
    """Lock and return a recovery case row (`SELECT ... FOR UPDATE`), or None."""
    return db.execute(_recovery_case_for_update_stmt(case_id)).scalar_one_or_none()


def list_farm_recovery_cases(
    db: Session,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
    status: str | None = None,
    due_date: date | None = None,
    animal_id: uuid.UUID | None = None,
) -> tuple[list[RecoveryCase], int]:
    """Return paginated recovery cases strictly scoped to `farm_id`."""
    stmt = select(RecoveryCase).where(RecoveryCase.farm_id == farm_id)
    if status is not None:
        stmt = stmt.where(RecoveryCase.status == status)
    if due_date is not None:
        stmt = stmt.where(RecoveryCase.due_date == due_date)
    if animal_id is not None:
        stmt = stmt.where(RecoveryCase.animal_id == animal_id)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(RecoveryCase.opened_at.desc(), RecoveryCase.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def get_followup_by_id(db: Session, followup_id: uuid.UUID) -> Followup | None:
    """Return a follow-up by UUID, or None."""
    return db.execute(
        select(Followup).where(Followup.id == followup_id)
    ).scalar_one_or_none()


def get_followup_by_id_for_update(
    db: Session,
    followup_id: uuid.UUID,
) -> Followup | None:
    """Lock and return a follow-up row (`SELECT ... FOR UPDATE`), or None."""
    return db.execute(_followup_for_update_stmt(followup_id)).scalar_one_or_none()


def list_followups_for_case_and_farm(
    db: Session,
    case_id: uuid.UUID,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Followup], int]:
    """Return paginated follow-ups strictly scoped to `(case_id, farm_id)`."""
    stmt = select(Followup).where(
        Followup.recovery_case_id == case_id,
        Followup.farm_id == farm_id,
    )
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(Followup.due_at.asc(), Followup.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def _overdue_planned_followups_stmt(
    farm_id: uuid.UUID,
    now: datetime,
    *,
    for_update: bool = False,
):
    stmt = (
        select(Followup)
        .where(
            Followup.farm_id == farm_id,
            Followup.status == "planned",
            Followup.due_at < now,
        )
        .order_by(Followup.due_at.asc(), Followup.id.asc())
    )
    if for_update:
        stmt = stmt.with_for_update()
    return stmt


def _overdue_planned_cases_stmt(
    farm_id: uuid.UUID,
    today: date,
    *,
    for_update: bool = False,
):
    stmt = (
        select(RecoveryCase)
        .where(
            RecoveryCase.farm_id == farm_id,
            RecoveryCase.status == "planned",
            RecoveryCase.due_date.is_not(None),
            RecoveryCase.due_date < today,
        )
        .order_by(RecoveryCase.due_date.asc(), RecoveryCase.id.asc())
    )
    if for_update:
        stmt = stmt.with_for_update()
    return stmt


def list_overdue_planned_followups_for_farm(
    db: Session,
    farm_id: uuid.UUID,
    now: datetime,
    *,
    for_update: bool = False,
) -> list[Followup]:
    """Return planned follow-ups on `farm_id` whose `due_at` is in the past."""
    return list(
        db.execute(
            _overdue_planned_followups_stmt(farm_id, now, for_update=for_update)
        ).scalars()
    )


def list_overdue_planned_cases_for_farm(
    db: Session,
    farm_id: uuid.UUID,
    today: date,
    *,
    for_update: bool = False,
) -> list[RecoveryCase]:
    """Return planned recovery cases on `farm_id` whose `due_date` is in the past."""
    return list(
        db.execute(
            _overdue_planned_cases_stmt(farm_id, today, for_update=for_update)
        ).scalars()
    )


def list_pending_reminder_jobs_for_followup(
    db: Session,
    followup_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> list[ReminderJob]:
    """Return pending reminder jobs linked to `followup_id` (optionally locked)."""
    stmt = (
        select(ReminderJob)
        .where(
            ReminderJob.followup_id == followup_id,
            ReminderJob.status == "pending",
        )
        .order_by(ReminderJob.scheduled_for.asc(), ReminderJob.id.asc())
    )
    if for_update:
        stmt = stmt.with_for_update()
    return list(db.execute(stmt).scalars())


def get_reminder_job_by_id(
    db: Session,
    reminder_id: uuid.UUID,
) -> ReminderJob | None:
    """Return a reminder job by UUID, or None."""
    return db.execute(
        select(ReminderJob).where(ReminderJob.id == reminder_id)
    ).scalar_one_or_none()


def get_reminder_job_by_id_for_update(
    db: Session,
    reminder_id: uuid.UUID,
) -> ReminderJob | None:
    """Lock and return a reminder job row (`SELECT ... FOR UPDATE`), or None."""
    return db.execute(_reminder_job_for_update_stmt(reminder_id)).scalar_one_or_none()


def get_reminder_job_by_idempotency_key(
    db: Session,
    idempotency_key: str,
) -> ReminderJob | None:
    """Return a reminder job matching `idempotency_key`, or None."""
    return db.execute(
        select(ReminderJob).where(ReminderJob.idempotency_key == idempotency_key)
    ).scalar_one_or_none()


def list_farm_reminders(
    db: Session,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
    status: str | None = None,
) -> tuple[list[ReminderJob], int]:
    """Return paginated reminder jobs strictly scoped to `farm_id`."""
    stmt = select(ReminderJob).where(ReminderJob.farm_id == farm_id)
    if status is not None:
        stmt = stmt.where(ReminderJob.status == status)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(ReminderJob.scheduled_for.asc(), ReminderJob.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total
