"""Repository helpers for bonus runs, bonus lines, milk batches, and shares."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.traceability import (
    BatchFarmShare,
    CooperativeBonusRun,
    FarmBonusLine,
    MilkBatch,
)


def _bonus_run_for_update_stmt(run_id: uuid.UUID):
    return (
        select(CooperativeBonusRun)
        .where(CooperativeBonusRun.id == run_id)
        .with_for_update()
    )


def _milk_batch_for_update_stmt(batch_id: uuid.UUID):
    return select(MilkBatch).where(MilkBatch.id == batch_id).with_for_update()


def get_bonus_run_by_id(
    db: Session,
    run_id: uuid.UUID,
) -> CooperativeBonusRun | None:
    return db.execute(
        select(CooperativeBonusRun).where(CooperativeBonusRun.id == run_id)
    ).scalar_one_or_none()


def get_bonus_run_by_id_for_update(
    db: Session,
    run_id: uuid.UUID,
) -> CooperativeBonusRun | None:
    return db.execute(_bonus_run_for_update_stmt(run_id)).scalar_one_or_none()


def list_cooperative_bonus_runs(
    db: Session,
    cooperative_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[CooperativeBonusRun], int]:
    stmt = select(CooperativeBonusRun).where(
        CooperativeBonusRun.cooperative_id == cooperative_id
    )
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(
                CooperativeBonusRun.period_end.desc(),
                CooperativeBonusRun.run_number.desc(),
            )
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def list_bonus_lines_for_run(
    db: Session,
    run_id: uuid.UUID,
) -> list[FarmBonusLine]:
    return list(
        db.execute(
            select(FarmBonusLine)
            .where(FarmBonusLine.bonus_run_id == run_id)
            .order_by(FarmBonusLine.created_at.asc(), FarmBonusLine.id.asc())
        ).scalars()
    )


def get_milk_batch_by_id(
    db: Session,
    batch_id: uuid.UUID,
) -> MilkBatch | None:
    return db.execute(
        select(MilkBatch).where(MilkBatch.id == batch_id)
    ).scalar_one_or_none()


def get_milk_batch_by_id_for_update(
    db: Session,
    batch_id: uuid.UUID,
) -> MilkBatch | None:
    return db.execute(_milk_batch_for_update_stmt(batch_id)).scalar_one_or_none()


def get_published_batch_by_qr_code(
    db: Session,
    public_qr_code: str,
) -> MilkBatch | None:
    return db.execute(
        select(MilkBatch).where(
            MilkBatch.public_qr_code == public_qr_code,
            MilkBatch.status == "published",
        )
    ).scalar_one_or_none()


def list_cooperative_milk_batches(
    db: Session,
    cooperative_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[MilkBatch], int]:
    stmt = select(MilkBatch).where(MilkBatch.cooperative_id == cooperative_id)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(
                MilkBatch.collection_period_end.desc(),
                MilkBatch.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def list_shares_for_batch(
    db: Session,
    batch_id: uuid.UUID,
) -> list[BatchFarmShare]:
    return list(
        db.execute(
            select(BatchFarmShare)
            .where(BatchFarmShare.batch_id == batch_id)
            .order_by(BatchFarmShare.created_at.asc(), BatchFarmShare.id.asc())
        ).scalars()
    )
