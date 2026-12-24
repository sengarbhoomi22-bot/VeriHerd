"""Repository helpers for complication categories, reproductive events, and complications."""

from datetime import datetime
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.reproduction import (
    Complication,
    ComplicationCategory,
    ReproductiveEvent,
)


def _reproductive_event_for_update_stmt(event_id: uuid.UUID):
    return (
        select(ReproductiveEvent)
        .where(ReproductiveEvent.id == event_id)
        .with_for_update()
    )


def get_complication_category_by_id(
    db: Session,
    category_id: uuid.UUID,
) -> ComplicationCategory | None:
    """Return a complication category by UUID, or None."""
    return db.execute(
        select(ComplicationCategory).where(ComplicationCategory.id == category_id)
    ).scalar_one_or_none()


def get_active_complication_category_by_id(
    db: Session,
    category_id: uuid.UUID,
) -> ComplicationCategory | None:
    """Return an active complication category by UUID, or None."""
    return db.execute(
        select(ComplicationCategory).where(
            ComplicationCategory.id == category_id,
            ComplicationCategory.is_active.is_(True),
        )
    ).scalar_one_or_none()


def get_complication_category_by_code(
    db: Session,
    code: str,
) -> ComplicationCategory | None:
    """Return a complication category by unique code, or None."""
    return db.execute(
        select(ComplicationCategory).where(ComplicationCategory.code == code)
    ).scalar_one_or_none()


def list_complication_categories(
    db: Session,
    *,
    include_inactive: bool,
    limit: int,
    offset: int,
) -> tuple[list[ComplicationCategory], int]:
    """Return paginated complication categories."""
    stmt = select(ComplicationCategory)
    if not include_inactive:
        stmt = stmt.where(ComplicationCategory.is_active.is_(True))
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(ComplicationCategory.group_name.asc(), ComplicationCategory.label.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def get_reproductive_event_by_id(
    db: Session,
    event_id: uuid.UUID,
) -> ReproductiveEvent | None:
    """Return a reproductive event by UUID, or None."""
    return db.execute(
        select(ReproductiveEvent).where(ReproductiveEvent.id == event_id)
    ).scalar_one_or_none()


def get_reproductive_event_by_id_for_update(
    db: Session,
    event_id: uuid.UUID,
) -> ReproductiveEvent | None:
    """Lock and return a reproductive event (`SELECT ... FOR UPDATE`), or None."""
    return db.execute(_reproductive_event_for_update_stmt(event_id)).scalar_one_or_none()


def list_reproductive_events_for_animal_and_farm(
    db: Session,
    animal_id: uuid.UUID,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[ReproductiveEvent], int]:
    """Return paginated reproductive events scoped strictly to `(animal_id, farm_id)`."""
    stmt = select(ReproductiveEvent).where(
        ReproductiveEvent.animal_id == animal_id,
        ReproductiveEvent.farm_id == farm_id,
    )
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(
                ReproductiveEvent.occurred_at.desc(),
                ReproductiveEvent.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def get_earliest_reproductive_event_at_for_animal_and_farm(
    db: Session,
    animal_id: uuid.UUID,
    farm_id: uuid.UUID,
) -> datetime | None:
    """Return the earliest `occurred_at` for `(animal_id, farm_id)`, or None."""
    stmt = select(func.min(ReproductiveEvent.occurred_at)).where(
        ReproductiveEvent.animal_id == animal_id,
        ReproductiveEvent.farm_id == farm_id,
    )
    return db.execute(stmt).scalar_one_or_none()


def has_reproductive_events_for_animal_and_farm(
    db: Session,
    animal_id: uuid.UUID,
    farm_id: uuid.UUID,
) -> bool:
    """Return True if any reproductive event exists for `(animal_id, farm_id)`."""
    stmt = (
        select(ReproductiveEvent.id)
        .where(
            ReproductiveEvent.animal_id == animal_id,
            ReproductiveEvent.farm_id == farm_id,
        )
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none() is not None


def get_complication_by_id(
    db: Session,
    complication_id: uuid.UUID,
) -> Complication | None:
    """Return a complication record by UUID, or None."""
    return db.execute(
        select(Complication).where(Complication.id == complication_id)
    ).scalar_one_or_none()


def get_complication_by_id_for_update(
    db: Session,
    complication_id: uuid.UUID,
) -> Complication | None:
    """Lock and return a complication row (`SELECT ... FOR UPDATE`), or None."""
    return db.execute(
        select(Complication)
        .where(Complication.id == complication_id)
        .with_for_update()
    ).scalar_one_or_none()


def list_complications_for_event_and_farm(
    db: Session,
    event_id: uuid.UUID,
    farm_id: uuid.UUID,
) -> list[Complication]:
    """Return complications linked to `(event_id, farm_id)`."""
    stmt = (
        select(Complication)
        .where(
            Complication.reproductive_event_id == event_id,
            Complication.farm_id == farm_id,
        )
        .order_by(Complication.created_at.asc(), Complication.id.asc())
    )
    return list(db.execute(stmt).scalars())


def list_complications_for_events_and_farm(
    db: Session,
    event_ids: list[uuid.UUID],
    farm_id: uuid.UUID,
) -> list[Complication]:
    """Return complications linked to any event in `event_ids` within `farm_id`."""
    if not event_ids:
        return []
    stmt = (
        select(Complication)
        .where(
            Complication.reproductive_event_id.in_(tuple(event_ids)),
            Complication.farm_id == farm_id,
        )
        .order_by(Complication.created_at.asc(), Complication.id.asc())
    )
    return list(db.execute(stmt).scalars())
