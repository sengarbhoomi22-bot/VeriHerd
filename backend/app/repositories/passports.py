"""Repository helpers for `field_checks`, `welfare_passports`, and `passport_consents`."""

from collections.abc import Collection
from datetime import datetime
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.passports import FieldCheck, PassportConsent, WelfarePassport


def _consent_for_update_stmt(consent_id: uuid.UUID):
    return (
        select(PassportConsent)
        .where(PassportConsent.id == consent_id)
        .with_for_update()
    )


def list_farm_field_checks(
    db: Session,
    farm_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[FieldCheck], int]:
    stmt = select(FieldCheck).where(FieldCheck.farm_id == farm_id)
    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    items = list(
        db.execute(
            stmt.order_by(FieldCheck.checked_at.desc(), FieldCheck.id.asc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    return items, total


def get_passport_by_id(
    db: Session,
    passport_id: uuid.UUID,
) -> WelfarePassport | None:
    return db.execute(
        select(WelfarePassport).where(WelfarePassport.id == passport_id)
    ).scalar_one_or_none()


def get_consent_by_id_for_update(
    db: Session,
    consent_id: uuid.UUID,
) -> PassportConsent | None:
    return db.execute(_consent_for_update_stmt(consent_id)).scalar_one_or_none()


def _valid_consent_for_actor_stmt(
    *,
    passport_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    actor_farm_ids: Collection[uuid.UUID],
    now: datetime,
):
    conditions = [PassportConsent.recipient_user_id == actor_user_id]
    if actor_farm_ids:
        conditions.append(PassportConsent.recipient_farm_id.in_(tuple(actor_farm_ids)))
    return (
        select(PassportConsent)
        .where(
            PassportConsent.passport_id == passport_id,
            PassportConsent.status == "active",
            PassportConsent.revoked_at.is_(None),
            or_(PassportConsent.expires_at.is_(None), PassportConsent.expires_at > now),
            or_(*conditions),
        )
        .order_by(PassportConsent.granted_at.desc(), PassportConsent.id.asc())
        .with_for_update()
    )


def get_valid_consent_for_actor(
    db: Session,
    *,
    passport_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    actor_farm_ids: Collection[uuid.UUID],
    now: datetime,
) -> PassportConsent | None:
    """Return an active, unexpired, non-revoked consent granting actor read access.

    Acquires a row lock (`SELECT ... FOR UPDATE`) to serialize against
    concurrent `revoke_passport_consent()` transactions in PostgreSQL.
    """
    return (
        db.execute(
            _valid_consent_for_actor_stmt(
                passport_id=passport_id,
                actor_user_id=actor_user_id,
                actor_farm_ids=actor_farm_ids,
                now=now,
            )
        )
        .scalars()
        .first()
    )
