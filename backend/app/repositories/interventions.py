"""Repository helpers for `intervention_logs` and `drug_declarations`."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.interventions import DrugDeclaration, InterventionLog


def _intervention_for_update_stmt(intervention_id: uuid.UUID):
    return (
        select(InterventionLog)
        .where(InterventionLog.id == intervention_id)
        .with_for_update()
    )


def _drug_declaration_for_update_stmt(declaration_id: uuid.UUID):
    return (
        select(DrugDeclaration)
        .where(DrugDeclaration.id == declaration_id)
        .with_for_update()
    )


def get_intervention_by_id(
    db: Session,
    intervention_id: uuid.UUID,
) -> InterventionLog | None:
    """Return an intervention log by UUID, or None."""
    return db.execute(
        select(InterventionLog).where(InterventionLog.id == intervention_id)
    ).scalar_one_or_none()


def get_intervention_by_id_for_update(
    db: Session,
    intervention_id: uuid.UUID,
) -> InterventionLog | None:
    """Lock and return an intervention log (`SELECT ... FOR UPDATE`), or None."""
    return db.execute(_intervention_for_update_stmt(intervention_id)).scalar_one_or_none()


def list_interventions_for_animal_and_farm(
    db: Session,
    animal_id: uuid.UUID,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[InterventionLog], int]:
    """Return paginated interventions strictly scoped to `(animal_id, farm_id)`."""
    stmt = select(InterventionLog).where(
        InterventionLog.animal_id == animal_id,
        InterventionLog.farm_id == farm_id,
    )
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(
                InterventionLog.occurred_at.desc(),
                InterventionLog.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def get_drug_declaration_by_id(
    db: Session,
    declaration_id: uuid.UUID,
) -> DrugDeclaration | None:
    """Return a drug declaration by UUID, or None."""
    return db.execute(
        select(DrugDeclaration).where(DrugDeclaration.id == declaration_id)
    ).scalar_one_or_none()


def get_drug_declaration_by_id_for_update(
    db: Session,
    declaration_id: uuid.UUID,
) -> DrugDeclaration | None:
    """Lock and return a drug declaration (`SELECT ... FOR UPDATE`), or None."""
    return db.execute(
        _drug_declaration_for_update_stmt(declaration_id)
    ).scalar_one_or_none()


def list_farm_drug_declarations(
    db: Session,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
    declaration_type: str | None = None,
    verification_status: str | None = None,
) -> tuple[list[DrugDeclaration], int]:
    """Return paginated drug declarations strictly scoped to `farm_id`."""
    stmt = select(DrugDeclaration).where(DrugDeclaration.farm_id == farm_id)
    if declaration_type is not None:
        stmt = stmt.where(DrugDeclaration.declaration_type == declaration_type)
    if verification_status is not None:
        stmt = stmt.where(DrugDeclaration.verification_status == verification_status)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(
                DrugDeclaration.declared_at.desc(),
                DrugDeclaration.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total
