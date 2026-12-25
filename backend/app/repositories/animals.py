"""Repository helpers for `animals` and `animal_transfers`."""

from collections.abc import Collection
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.animals import Animal, AnimalTransfer


def _animal_for_update_stmt(animal_id: uuid.UUID):
    return select(Animal).where(Animal.id == animal_id).with_for_update()


def _transfer_for_update_stmt(transfer_id: uuid.UUID):
    return (
        select(AnimalTransfer)
        .where(AnimalTransfer.id == transfer_id)
        .with_for_update()
    )


def get_animal_by_id(db: Session, animal_id: uuid.UUID) -> Animal | None:
    """Return an animal by UUID, or None."""
    return db.execute(select(Animal).where(Animal.id == animal_id)).scalar_one_or_none()


def get_animal_by_id_for_update(db: Session, animal_id: uuid.UUID) -> Animal | None:
    """Lock and return an animal row (`SELECT ... FOR UPDATE`), or None."""
    return db.execute(_animal_for_update_stmt(animal_id)).scalar_one_or_none()


def get_animal_by_pashu_aadhaar_tag(
    db: Session,
    tag: str,
) -> Animal | None:
    """Return an animal matching an external Pashu Aadhaar tag, or None."""
    return db.execute(
        select(Animal).where(Animal.pashu_aadhaar_tag == tag)
    ).scalar_one_or_none()


def has_offspring_for_mother_on_farm(
    db: Session,
    mother_animal_id: uuid.UUID,
    farm_id: uuid.UUID,
) -> bool:
    """Return True if any animal on `farm_id` references `mother_animal_id`."""
    stmt = (
        select(Animal.id)
        .where(
            Animal.mother_animal_id == mother_animal_id,
            Animal.current_farm_id == farm_id,
        )
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none() is not None


def list_farm_animals(
    db: Session,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
    status: str | None = None,
    species: str | None = None,
) -> tuple[list[Animal], int]:
    """Return paginated animals currently belonging to `farm_id`."""
    stmt = select(Animal).where(Animal.current_farm_id == farm_id)
    if status is not None:
        stmt = stmt.where(Animal.status == status)
    if species is not None:
        stmt = stmt.where(Animal.species == species)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(Animal.created_at.desc(), Animal.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def get_transfer_by_id(
    db: Session,
    transfer_id: uuid.UUID,
) -> AnimalTransfer | None:
    """Return a transfer record by UUID, or None."""
    return db.execute(
        select(AnimalTransfer).where(AnimalTransfer.id == transfer_id)
    ).scalar_one_or_none()


def get_transfer_by_id_for_update(
    db: Session,
    transfer_id: uuid.UUID,
) -> AnimalTransfer | None:
    """Lock and return a transfer row (`SELECT ... FOR UPDATE`), or None."""
    return db.execute(_transfer_for_update_stmt(transfer_id)).scalar_one_or_none()


def get_pending_transfer_for_animal(
    db: Session,
    animal_id: uuid.UUID,
) -> AnimalTransfer | None:
    """Return the active pending transfer for `animal_id`, if any."""
    return db.execute(
        select(AnimalTransfer).where(
            AnimalTransfer.animal_id == animal_id,
            AnimalTransfer.status == "pending",
        )
    ).scalar_one_or_none()


def list_transfers_for_animal_and_farms(
    db: Session,
    animal_id: uuid.UUID,
    authorized_farm_ids: Collection[uuid.UUID],
    *,
    limit: int,
    offset: int,
) -> tuple[list[AnimalTransfer], int]:
    """Return paginated transfers for `animal_id` involving any authorized farm."""
    farm_ids = tuple(authorized_farm_ids)
    if not farm_ids:
        return [], 0
    stmt = select(AnimalTransfer).where(
        AnimalTransfer.animal_id == animal_id,
        or_(
            AnimalTransfer.from_farm_id.in_(farm_ids),
            AnimalTransfer.to_farm_id.in_(farm_ids),
        ),
    )
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(AnimalTransfer.created_at.desc(), AnimalTransfer.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total
