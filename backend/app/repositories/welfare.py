"""Repository helpers for `welfare_rule_versions` and `welfare_tiers`."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.welfare import WelfareRuleVersion, WelfareTier


def _rule_version_for_update_stmt(rule_version_id: uuid.UUID):
    return (
        select(WelfareRuleVersion)
        .where(WelfareRuleVersion.id == rule_version_id)
        .with_for_update()
    )


def get_rule_version_by_id(
    db: Session,
    rule_version_id: uuid.UUID,
) -> WelfareRuleVersion | None:
    return db.execute(
        select(WelfareRuleVersion).where(WelfareRuleVersion.id == rule_version_id)
    ).scalar_one_or_none()


def get_rule_version_by_id_for_update(
    db: Session,
    rule_version_id: uuid.UUID,
) -> WelfareRuleVersion | None:
    return db.execute(
        _rule_version_for_update_stmt(rule_version_id)
    ).scalar_one_or_none()


def get_rule_version_by_code(
    db: Session,
    version_code: str,
) -> WelfareRuleVersion | None:
    return db.execute(
        select(WelfareRuleVersion).where(
            WelfareRuleVersion.version_code == version_code
        )
    ).scalar_one_or_none()


def list_rule_versions(
    db: Session,
    *,
    approved_only: bool,
    limit: int,
    offset: int,
) -> tuple[list[WelfareRuleVersion], int]:
    stmt = select(WelfareRuleVersion)
    if approved_only:
        stmt = stmt.where(WelfareRuleVersion.status == "approved")
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(WelfareRuleVersion.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def get_welfare_tier_by_id(
    db: Session,
    tier_id: uuid.UUID,
) -> WelfareTier | None:
    return db.execute(
        select(WelfareTier).where(WelfareTier.id == tier_id)
    ).scalar_one_or_none()


def list_farm_welfare_tiers(
    db: Session,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[WelfareTier], int]:
    stmt = select(WelfareTier).where(WelfareTier.farm_id == farm_id)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(WelfareTier.period_end.desc(), WelfareTier.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total
