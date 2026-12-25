"""Repository helpers for `ai_summaries` and Option-A-scoped clinical retrieval."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ai import AiSummary


def list_ai_summaries_for_animal_and_farm(
    db: Session,
    animal_id: uuid.UUID,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[AiSummary], int]:
    """Return paginated AI summaries scoped strictly to `(animal_id, farm_id)`."""
    stmt = select(AiSummary).where(
        AiSummary.animal_id == animal_id,
        AiSummary.farm_id == farm_id,
    )
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(AiSummary.created_at.desc(), AiSummary.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total
