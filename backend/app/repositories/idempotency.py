"""Repository helpers for `idempotency_keys` (M10).

All statements run inside the caller's transaction. `insert_idempotency_key`
uses `INSERT ... ON CONFLICT DO NOTHING` so a concurrent same-key request
waits on the unique index and then observes the committed winner instead of
raising `IntegrityError`.
"""

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.idempotency import IdempotencyKey


def insert_idempotency_key(
    db: Session,
    *,
    actor_user_id: uuid.UUID,
    idempotency_key: str,
    endpoint_scope: str,
    request_path: str,
    request_fingerprint: str,
    expires_at: datetime,
) -> Optional[uuid.UUID]:
    """Provisionally insert a key row; return its id, or None on conflict."""
    stmt = (
        pg_insert(IdempotencyKey)
        .values(
            actor_user_id=actor_user_id,
            idempotency_key=idempotency_key,
            endpoint_scope=endpoint_scope,
            request_path=request_path,
            request_fingerprint=request_fingerprint,
            expires_at=expires_at,
        )
        .on_conflict_do_nothing(
            index_elements=["actor_user_id", "idempotency_key"]
        )
        .returning(IdempotencyKey.id)
    )
    return db.execute(stmt).scalar_one_or_none()


def get_idempotency_key(
    db: Session,
    actor_user_id: uuid.UUID,
    idempotency_key: str,
) -> Optional[IdempotencyKey]:
    """Return the committed idempotency record for `(actor, key)`, or None."""
    return db.execute(
        select(IdempotencyKey).where(
            IdempotencyKey.actor_user_id == actor_user_id,
            IdempotencyKey.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()


def get_idempotency_key_by_id(
    db: Session, key_id: uuid.UUID
) -> Optional[IdempotencyKey]:
    """Return an idempotency record by primary key, or None."""
    return db.get(IdempotencyKey, key_id)


def delete_expired_idempotency_key(
    db: Session, key_id: uuid.UUID, *, now: datetime
) -> bool:
    """Delete the record only if still expired; True when this call removed it."""
    result = db.execute(
        delete(IdempotencyKey).where(
            IdempotencyKey.id == key_id,
            IdempotencyKey.expires_at <= now,
        )
    )
    return result.rowcount == 1


def complete_idempotency_key(
    record: IdempotencyKey,
    *,
    response_status: int,
    response_body: dict[str, Any],
    resource_type: Optional[str],
    resource_id: Optional[uuid.UUID],
    farm_id: Optional[uuid.UUID],
    completed_at: datetime,
) -> None:
    """Populate the response triple on a provisional record before commit."""
    record.response_status = response_status
    record.response_body = response_body
    record.resource_type = resource_type
    record.resource_id = resource_id
    record.farm_id = farm_id
    record.completed_at = completed_at
